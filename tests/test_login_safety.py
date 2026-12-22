"""Offline regression checks for the Passenger entry point and participant routes."""

import io
import logging
import unittest
from unittest.mock import patch

import mysql.connector

from models import User


class LoginSafetyTests(unittest.TestCase):
    def stub(self, target, **kwargs):
        replacement = patch(target, **kwargs)
        self.addCleanup(replacement.stop)
        return replacement.start()

    def setUp(self):
        # Block the driver before importing the WSGI module, even on a configured host.
        self.stub('dotenv.load_dotenv', return_value=False)
        self.connect = self.stub(
            'mysql.connector.connect', side_effect=AssertionError('Unexpected DB connection')
        )
        # Exercise the diagnostics code without writing the deployment's log file.
        self.log = io.StringIO()
        logger = logging.Logger('offline-diagnostics', level=logging.INFO)
        logger.addHandler(logging.StreamHandler(self.log))
        self.stub('services.diagnostics.log', new=logger)
        import app

        self.module = app
        self.app = app.create_app()
        self.app.config.update(TESTING=True, SECRET_KEY='offline-test-only')
        self.client = self.app.test_client()
        self.user = User(user_id='fixture-id', username='fixture-name')
        self.form = {'user_id': self.user.user_id, 'username': self.user.username.upper()}
        self.lookup = self.stub('blueprints.auth.get_user_by_id', return_value=self.user)
        self.create = self.stub('blueprints.auth.get_or_create_user', return_value=self.user)
        self.rename = self.stub('blueprints.auth.update_username')

    def tearDown(self):
        self.connect.assert_not_called()
        self.rename.assert_not_called()

    def sign_in(self):
        with self.client.session_transaction() as state:
            state['user_id'] = self.user.user_id
            state['pending_baseline_user_id'] = self.user.user_id

    def test_wsgi_and_repeated_startup_do_not_touch_mysql(self):
        for app in (self.module.application, self.app, self.module.create_app()):
            response = app.test_client().get('/', environ_overrides={
                'SCRIPT_NAME': '/Health-Moment-Study',
            })
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'/Health-Moment-Study/api/user-exists', response.data)
        self.lookup.assert_not_called()
        self.create.assert_not_called()

    def test_id_check_never_creates_a_user(self):
        for method in ('GET', 'POST'):
            self.assertEqual(self.client.open('/api/user-exists', method=method).status_code, 400)
        self.lookup.assert_not_called()
        for record in (None, self.user):
            self.lookup.return_value = record
            fields = {'user_id': self.user.user_id}
            for response in (
                self.client.get('/api/user-exists', query_string=fields),
                self.client.post('/api/user-exists', data=fields),
            ):
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json(), {'exists': record is not None})
        self.create.assert_not_called()

    def test_returning_user_reaches_dashboard_without_writes(self):
        self.user.baseline_completed = True
        self.user.calendar_start_date = 1767290400
        self.stub('blueprints.dashboard.get_user_by_id', return_value=self.user)
        self.stub('services.dashboard_service.count_completed_rows', return_value=0)
        response = self.client.post('/', data=self.form, follow_redirects=True)
        self.assertEqual(response.request.path, '/dashboard')
        self.assertEqual(response.status_code, 200)
        self.create.assert_not_called()
        with self.client.session_transaction() as state:
            self.assertEqual(state['user_id'], self.user.user_id)
            self.assertNotIn('pending_baseline_user_id', state)

    def test_returning_user_with_incomplete_setup_reaches_baseline(self):
        response = self.client.post('/', data=self.form, follow_redirects=True)
        self.assertEqual(response.request.path, '/baseline-info')
        self.assertEqual(response.status_code, 200)
        self.create.assert_not_called()

    def test_name_mismatch_does_not_change_or_sign_in_user(self):
        # Another signup could have claimed the ID while the dialog was open.
        fields = {**self.form, 'username': 'different-name'}
        for data in (fields, {**fields, 'confirm_create': '1'}):
            response = self.client.post('/', data=data)
            self.assertIn(b'does not match', response.data)
        with self.client.session_transaction() as state:
            self.assertNotIn('user_id', state)
        self.create.assert_not_called()

    def test_no_signup_without_explicit_confirmation(self):
        self.lookup.return_value = None
        for fields in (self.form, {**self.form, 'confirm_create': '0'}):
            response = self.client.post('/', data=fields)
            self.assertEqual(response.status_code, 200)
        self.create.assert_not_called()
        with self.client.session_transaction() as state:
            self.assertNotIn('user_id', state)

    def test_confirmed_new_user_starts_baseline(self):
        self.lookup.return_value = None
        response = self.client.post('/', data={**self.form, 'confirm_create': '1'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, '/baseline-info')
        self.create.assert_called_once_with(self.user.user_id, self.user.username)
        with self.client.session_transaction() as state:
            self.assertEqual(state['pending_baseline_user_id'], self.user.user_id)

    def test_no_session_or_missing_account(self):
        self.assertEqual(self.client.get('/baseline-status').status_code, 401)
        self.lookup.assert_not_called()
        self.sign_in()
        self.lookup.return_value = None
        self.assertEqual(self.client.get('/baseline-status').status_code, 404)
        self.create.assert_not_called()

    def test_old_stream_clients_receive_a_finite_response_without_mysql(self):
        self.assertEqual(self.client.get('/baseline-status-stream').status_code, 401)
        self.sign_in()
        with self.client.get('/baseline-status-stream') as response:
            self.lookup.assert_not_called()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.mimetype, 'text/event-stream')
            self.assertIsNotNone(response.content_length)
            self.assertEqual(response.data, b'retry: 60000\n\n')

    def test_poll_reports_progress_without_changing_data(self):
        self.sign_in()
        for complete in (False, True):
            self.user.baseline_completed = complete
            self.user.calendar_start_date = 1767290400 if complete else None
            response = self.client.get('/baseline-status')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json(), {
                'baseline_completed': complete,
                'calendar_start_date': '2026-01-01' if complete else None,
                'date_selected': complete,
                'all_completed': complete,
            })
        self.create.assert_not_called()

    def test_database_errors_are_retryable_and_do_not_trigger_signup(self):
        self.lookup.side_effect = mysql.connector.Error('private-db-detail')
        check = self.client.post('/api/user-exists', data={'user_id': self.user.user_id})
        login = self.client.post('/', data={**self.form, 'confirm_create': '1'})
        with self.client.session_transaction() as state:
            self.assertNotIn('user_id', state)
        self.sign_in()
        status = self.client.get('/baseline-status')
        for response in (check, login, status):
            self.assertEqual(response.status_code, 503)
            for secret in ('private-db-detail', self.user.user_id, self.user.username):
                self.assertNotIn(secret, response.get_data(as_text=True).lower())
        self.assertNotIn('exists', check.get_json())
        self.assertIn('error', check.get_json())
        self.assertIn('error', status.get_json())
        self.create.assert_not_called()
        with self.client.session_transaction() as state:
            self.assertEqual(state['user_id'], self.user.user_id)

    def test_diagnostics_exclude_personal_data_and_raw_errors(self):
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        self.lookup.side_effect = mysql.connector.Error('private-db-detail', errno=1040)
        self.client.post('/', data=self.form)
        self.lookup.side_effect = RuntimeError('private-app-detail')
        response = self.client.get('/api/user-exists', query_string={'user_id': self.user.user_id})
        self.assertEqual(response.status_code, 500)
        output = self.log.getvalue().lower()
        for expected in ('errno=1040', 'status=503', 'status=500', 'runtimeerror', 'elapsed_ms='):
            self.assertIn(expected, output)
        for secret in ('private-db-detail', 'private-app-detail', self.user.user_id, self.user.username):
            self.assertNotIn(secret, output)


if __name__ == '__main__':
    unittest.main()
