from flask import Flask, request, jsonify, send_from_directory
import csv
import os
from difflib import get_close_matches
import urllib.parse

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(APP_DIR, 'keyword_commandsfianl.csv')

def load_data(path=CSV_PATH):
    data = {}
    if not os.path.exists(path):
        return data
    with open(path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = (row.get('Keyword') or '').strip()
            cmds = row.get('Commands') or ''
            # split commands into lines and strip
            lines = [ln.strip() for ln in cmds.splitlines() if ln.strip()]
            data[key.lower()] = lines
    return data

app = Flask(__name__, static_folder='static', static_url_path='')
DATA = load_data()


@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/api/query')
def query():
    q = request.args.get('q', '') or ''
    qv = q.strip().lower()
    if not qv:
        return jsonify({'error': 'empty query'}), 400
    def make_command_obj(cmd_text):
        # create doc links targeted to the specific command when possible
        # attempt to detect the main verb (e.g. get, describe, apply)
        verbs = ['get','describe','create','apply','delete','logs','exec','port-forward','scale','rollout','cp','expose','run','annotate','label','patch','replace','explain']
        low = cmd_text.lower()
        found = None
        for v in verbs:
            if f" {v} " in f" {low} " or low.startswith(v + ' ') or (' ' + v + ' ') in low:
                found = v
                break

        # Kubernetes: prefer the kubectl commands reference anchor when we have a verb
        if found:
            k8s_direct = f"https://kubernetes.io/docs/reference/generated/kubectl/kubectl-commands/#{found}"
        else:
            k8s_direct = None

        # OpenShift: prefer container-platform search for the full command text
        qenc = urllib.parse.quote_plus(cmd_text)
        k8s_search = f"https://kubernetes.io/docs/search/?q={qenc}"
        ocp_search = f"https://docs.openshift.com/container-platform/latest/search.html?q={qenc}"

        kubernetes_link = k8s_direct or k8s_search
        openshift_link = ocp_search

        return {'text': cmd_text, 'docs': {'kubernetes': kubernetes_link, 'openshift': openshift_link}}

    matches = []

    # 1) exact keyword match
    if qv in DATA:
        cmds = [make_command_obj(c) for c in DATA[qv]]
        matches.append({'keyword': qv, 'commands': cmds})
        return jsonify({'matches': matches})

    # 2) keyword substring matching (keyword contains q or v.v.)
    substring_matches = []
    for k, v in DATA.items():
        if k in qv or qv in k:
            substring_matches.append({'keyword': k, 'commands': [make_command_obj(c) for c in v]})
    if substring_matches:
        return jsonify({'matches': substring_matches})

    # 3) command-content matching: if the query appears in any command line,
    # return those command lines (for that keyword) so queries like 'pvc'
    # return all commands that reference 'pvc'.
    cmd_content_matches = []
    for k, v in DATA.items():
        matched_cmds = [c for c in v if qv in c.lower()]
        if matched_cmds:
            cmd_content_matches.append({'keyword': k, 'commands': [make_command_obj(c) for c in matched_cmds]})
    if cmd_content_matches:
        return jsonify({'matches': cmd_content_matches})

    # 4) fuzzy close matches by keyword (stricter)
    keys = list(DATA.keys())
    close = get_close_matches(qv, keys, n=5, cutoff=0.65)
    if close:
        return jsonify({'matches': [{'keyword': k, 'commands': [make_command_obj(c) for c in DATA[k]]} for k in close]})

    # No matches
    return jsonify({
        'matches': [],
        'message': 'Please provide a query related to OpenShift commands (e.g. "get", "create", "oc logs").'
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
