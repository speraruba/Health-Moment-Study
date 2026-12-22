const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const settle = () => new Promise(resolve => setImmediate(resolve));
class Element {
    value = ''; textContent = ''; dataset = {}; hidden = false; disabled = false;
    events = {}; children = []; classList = Object.assign(new Set(), {
        toggle(key, present) { if (present) this.add(key); else this.delete(key) },
        contains(key) { return this.has(key) },
        remove(key) { this.delete(key) }
    });
    addEventListener(key, fn) { this.events[key] = fn }
    emit(key, args={}) { this.events[key]?.({target: this, preventDefault(){}, ...args}) }
    focus() {}
    setAttribute(k,v) { this[k] = v }
    removeAttribute(k) { delete this[k] }
    appendChild(el) { this.children.push(el) }
    reportValidity() { return true }
}
function page(template, completed=false) {
    const html = readFileSync(join(__dirname, '../templates', template+'.html'), 'utf-8');
    const js = html.match(/<script>([\s\S]+?)<\/script>/)[1]
        .replace(/\{\{\s*url_for\('auth.user_exists'\).*?\}\}/, '"/Health-Moment-Study/api/user-exists"');
    const fields = {};
    for (const [,key] of html.matchAll(/\bid="([\w-]+)"/g)) fields[key] = new Element();
    const document = Object.assign(new Element(), {
        body: new Element(), getElementById: key=>fields[key], createElement: () => new Element()
    });
    const requests = [], posts = [], timers = new Map();
    let timerId=0;
    const window = Object.assign(new Element(), {
        setTimeout(fn, delay){ timers.set(++timerId, {fn, delay}); return timerId },
        clearTimeout(id){ timers.delete(id) }
    });
    function fetch(url,opts) {
        return new Promise((resolve,reject) => {
            requests.push({url,opts,reply:(code,body)=>resolve({
                status:code, ok:code >= 200 && code < 300,
                json:async()=>{ if(body===undefined) throw Error('invalid JSON'); return body }
            }), reject});
            opts.signal.addEventListener('abort', ()=>reject(Error('aborted')), {once:true});
        })
    }
    if (template === 'login') {
        fields['new-user-modal'].hidden = true;
        fields['login-error'].hidden = true;
        fields.username.value = 'Synthetic';
        fields.user_id.value = ' Synthetic%+& ';
        fields['login-form'].submit = () => posts.push(fields['confirm-create'].value);
    } else {
        document.body.dataset.baselineStatusUrl = '/Health-Moment-Study/baseline-status';
        fields['login-again'].hidden = true;
        fields['continue-btn'].disabled = true;
        fields['baseline-status'].classList.add(completed?'status-done':'status-pending');
    }
    vm.runInNewContext(js,{window, document, fetch, URLSearchParams, AbortController});
    function tick(delay) {
        assert.equal(timers.size, 1);
        const [[id, action]] = timers;
        assert.equal(action.delay,delay);
        timers.delete(id);
        action.fn();
    }
    return {window,document,fields,requests,posts,tick,timers,submit:()=>fields['login-form'].emit('submit')};
}
test('login failures leave inputs editable, never show creation dialog, retry succeeds once', async()=>{
    const {fields, requests, posts, submit, tick, timers, window} = page('login');
    for (const [code,body] of [[500,{exists:false}],[503,{}],[200,undefined],[200,null],[200,{exists:"false"}],['timeout'],['network']]) {
        submit(); submit();
        assert.equal(requests.length,1);
        const check = requests.pop();
        assert.equal(check.url,'/Health-Moment-Study/api/user-exists');
        assert.equal(check.opts.method,'POST');
        assert.equal(check.opts.body.get('user_id'),'Synthetic%+&');
        assert.equal(fields['login-submit-btn'].disabled,true);
        if (code==='timeout') tick(12000);
        else if (code==='network') check.reject(Error());
        else check.reply(code,body);
        await settle();
        assert.equal(timers.size,0);
        assert.equal(fields['new-user-modal'].hidden,true);
        assert.equal(fields['login-error'].hidden,false);
        assert.equal(fields.user_id.readOnly,false);
        assert.equal(fields['login-submit-btn'].disabled,false);
        assert.equal(posts.length,0);
    }
    submit(); requests.pop().reply(200,{exists:true}); await settle();
    submit(); assert.equal(requests.length,0); assert.deepEqual(posts,['']);
    window.emit('pagehide'); window.emit('pageshow',{persisted:true});
    assert.equal(fields['login-submit-btn'].disabled,false);
    assert.equal(fields['new-user-modal'].hidden,true);
});
test('explicit confirmation only for the checked ID', async()=>{
    const {fields, requests, posts, submit, document, window} = page('login');
    for(const action of ['dismiss','change','confirm']) {
        submit(); requests.pop().reply(200,{exists:false}); await settle();
        assert.equal(fields['new-user-modal'].hidden,false);
        assert.equal(posts.length,0);
        if(action==='dismiss') document.emit('keydown',{key:'Escape'});
        if(action==='change') fields.user_id.value='other';
        fields['confirm-create-user'].emit('click');
        fields['confirm-create-user'].emit('click');
        assert.equal(fields['new-user-modal'].hidden,true);
        assert.deepEqual(posts, action==='confirm'?['1']:[]);
    }
    window.emit('pagehide'); window.emit('pageshow',{persisted:true});
    assert.equal(fields['confirm-create'].value,'');
    submit(); const pending=requests.pop(); window.emit('pagehide');
    assert.equal(pending.opts.signal.aborted,true);
    await settle(); assert.equal(fields['new-user-modal'].hidden,true);
});
test('status retries after HTTP errors and timeout, preserving selected date',async()=>{
    const {fields,requests,tick,timers} = page('baseline_info');
    const select=fields['calendar-start-date'];
    assert.equal(select.children.length,5);
    select.value=select.children[2].value; select.emit('change');
    for(const [delay,code,body] of [[5000,500,{}],[10000,404,undefined],[20000,200,{}],[40000,'timeout'],[60000,503,{}],[60000,200,{baseline_completed:false}]]) {
        tick(delay); const request=requests.pop();
        assert.equal(request.url,'/Health-Moment-Study/baseline-status');
        if(code==='timeout') tick(12000);
        else request.reply(code,body);
        await settle();
        assert.equal(fields['continue-btn'].disabled,true);
        assert.equal(fields['calendar-start-date-value'].value,select.value);
        if (delay===5000) assert.match(fields['status-note'].textContent,/retry/);
    }
    tick(5000); requests.pop().reply(200,{baseline_completed:true}); await settle();
    assert.equal(fields['continue-btn'].disabled,false);
    assert.equal(fields['baseline-link'].href,'#');
    assert.equal(timers.size,0);
    assert.equal(page('baseline_info',true).timers.size,0);
});
test('pause hidden pages, abort old checks, resume once',async()=>{
    const {document,window,requests,tick,timers} = page('baseline_info');
    tick(5000);
    document.hidden=true; document.emit('visibilitychange');
    assert.equal(requests[0].opts.signal.aborted,true);
    document.hidden=false; document.emit('visibilitychange');
    window.emit('pageshow',{persisted:true}); await settle(); tick(0);
    assert.equal(requests.length,2);
    requests[1].reply(200,{baseline_completed:false}); await settle();
    window.emit('pagehide'); assert.equal(timers.size,0);
});
test('stale sessions stop polling and present login link',async()=>{
    for(const [code,body] of [[401,undefined],[404,{error:'User not found'}]]) {
        const {fields,requests,tick,timers,document} = page('baseline_info');
        tick(5000); requests[0].reply(code,body); await settle();
        assert.equal(fields['login-again'].hidden,false);
        assert.equal(fields['continue-btn'].disabled,true);
        document.emit('visibilitychange');
        assert.equal(timers.size,0);
    }
});
