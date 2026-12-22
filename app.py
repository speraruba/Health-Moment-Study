from time import monotonic

from flask import jsonify, render_template, request
from mysql.connector import Error as MySQLError

from blueprints.auth import bp as auth_bp
from blueprints.dashboard import bp as dashboard_bp
from blueprints.webhook import bp as webhook_bp
from services.db_service import initialize_database
from services.diagnostics import StudyApp, configure_diagnostics, record_exception


def create_app():
    started = monotonic()
    app = StudyApp(__name__)
    app.secret_key = 'your_secret_key_here'

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(webhook_bp)

    # Passenger starts a new process on demand. Never migrate or backfill here.
    @app.cli.command('init-db')
    def init_db():
        """Create missing tables for a new, empty installation."""
        initialize_database()

    @app.errorhandler(MySQLError)
    def database_unavailable(exc):
        record_exception(exc)
        message = 'The study service is temporarily unavailable. Please try again shortly.'
        if request.endpoint == 'auth.login':
            return render_template('login.html', error=message), 503
        if request.endpoint in ('auth.baseline_info', 'dashboard.dashboard'):
            return message, 503, {'Content-Type': 'text/plain; charset=utf-8'}
        return jsonify(error=message), 503

    configure_diagnostics(app, started)

    return app


app = create_app()
application = app


if __name__ == '__main__':
    app.run(port=5001, debug=True)
