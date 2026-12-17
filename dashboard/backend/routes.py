"""API routes for the dashboard.
Endpoints (JSON responses):
- GET /api/settings                         -> {capital, risk}
- POST /api/settings                        (json: {capital, risk})
- GET /api/agents                           -> list of agents with details
- POST /api/agents/<name>/toggle            -> toggle enabled flag
- GET /api/agents/<name>/details            -> file path + function signatures
"""
import os
import ast
from flask import Blueprint, jsonify, request, current_app
from .database import get_db

api_bp = Blueprint('api', __name__)

@api_bp.route('/settings', methods=['GET'])
def get_settings():
    db = get_db(current_app)
    row = db.execute('SELECT capital, risk FROM settings WHERE id = 1').fetchone()
    return jsonify(dict(row))

@api_bp.route('/settings', methods=['POST'])
def update_settings():
    data = request.get_json()
    capital = data.get('capital')
    risk = data.get('risk')
    db = get_db(current_app)
    db.execute('UPDATE settings SET capital = ?, risk = ? WHERE id = 1', (capital, risk))
    db.commit()
    return jsonify({"status": "ok"})

NON_AGENT_FILES = {'__init__.py', 'dashboard_config.py'}


def _load_agents_from_fs():
    agents_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'agents'))
    agents = []
    for fname in os.listdir(agents_dir):
        if fname.endswith('.py') and fname not in NON_AGENT_FILES:
            name = fname.replace('.py', '')
            path = os.path.join(agents_dir, fname)
            agents.append((name, path))
    return agents


@api_bp.route('/agents', methods=['GET'])
def list_agents():
    db = get_db(current_app)
    agents = _load_agents_from_fs()
    valid_names = {name for name, _ in agents}
    # Remove any stale helper entries (e.g. dashboard_config)
    db.execute('DELETE FROM agents WHERE name NOT IN ({})'.format(','.join('?' for _ in valid_names)), tuple(valid_names))
    # Ensure DB has rows for all agents
    for name, path in agents:
        cur = db.execute('SELECT id FROM agents WHERE name = ?', (name,))
        if cur.fetchone() is None:
            db.execute('INSERT INTO agents (name, path, enabled) VALUES (?,?,0)', (name, path))
    db.commit()
    rows = db.execute('SELECT name, path, enabled FROM agents').fetchall()
    return jsonify([dict(row) for row in rows])

@api_bp.route('/agents/<agent_name>/toggle', methods=['POST'])
def toggle_agent(agent_name):
    db = get_db(current_app)
    cur = db.execute('SELECT enabled FROM agents WHERE name = ?', (agent_name,))
    row = cur.fetchone()
    if row is None:
        return jsonify({"error": "Agent not found"}), 404
    new_state = 0 if row['enabled'] else 1
    db.execute('UPDATE agents SET enabled = ? WHERE name = ?', (new_state, agent_name))
    db.commit()
    return jsonify({"name": agent_name, "enabled": bool(new_state)})

def _extract_functions(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        source = f.read()
    tree = ast.parse(source)
    funcs = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.FunctionDef):
            args = [a.arg for a in node.args.args]
            signature = f"def {node.name}({', '.join(args)})"
            doc = ast.get_docstring(node)
            funcs.append({"signature": signature, "doc": doc})
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    args = [a.arg for a in item.args.args]
                    signature = f"{node.name}.{item.name}({', '.join(args)})"
                    doc = ast.get_docstring(item)
                    funcs.append({"signature": signature, "doc": doc})
    return funcs

@api_bp.route('/agents/<agent_name>/details', methods=['GET'])
def agent_details(agent_name):
    db = get_db(current_app)
    cur = db.execute('SELECT path FROM agents WHERE name = ?', (agent_name,))
    row = cur.fetchone()
    if row is None:
        return jsonify({"error": "Agent not found"}), 404
    path = row['path']
    functions = _extract_functions(path)
    return jsonify({"name": agent_name, "path": path, "functions": functions})


@api_bp.route('/watchlist', methods=['GET'])
def get_watchlist():
    from main import load_watchlist
    return jsonify({"symbols": load_watchlist()})


@api_bp.route('/scan', methods=['POST'])
def run_scan():
    from datetime import datetime
    from main import load_watchlist, run_daily_scan
    from agents.dashboard_config import get_capital, get_risk_pct

    payload = request.get_json(silent=True) or {}
    raw_symbols = payload.get('symbols')
    if isinstance(raw_symbols, str):
        symbols = [s.strip().upper() for s in raw_symbols.replace(',', ' ').split() if s.strip()]
    elif isinstance(raw_symbols, list) and raw_symbols:
        symbols = [str(s).strip().upper() for s in raw_symbols if str(s).strip()]
    else:
        symbols = load_watchlist()

    notify = bool(payload.get('notify', False))
    results = run_daily_scan(symbols=symbols, notify=notify)
    return jsonify({
        "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "equity": get_capital(),
        "risk_pct": round(get_risk_pct() * 100.0, 2),
        "count": len(results),
        "results": results
    })


@api_bp.route('/reports', methods=['GET'])
def list_reports():
    from config.settings import REPORTS_DIR
    if not REPORTS_DIR.exists():
        return jsonify([])
    files = sorted(
        [f.name for f in REPORTS_DIR.iterdir() if f.is_file() and f.suffix in ('.html', '.md')],
        reverse=True
    )
    return jsonify(files)


@api_bp.route('/reports/<path:filename>', methods=['GET'])
def serve_report(filename):
    from flask import send_from_directory
    from config.settings import REPORTS_DIR
    return send_from_directory(str(REPORTS_DIR), filename)


@api_bp.route('/journal', methods=['GET'])
def list_journal():
    from agents.position_journal import PositionJournal
    status = request.args.get('status', 'ALL')
    journal = PositionJournal()
    return jsonify(journal.list_positions(status=status))


@api_bp.route('/journal', methods=['POST'])
def add_journal_trade():
    from agents.position_journal import PositionJournal
    data = request.get_json() or {}
    required = ('symbol', 'entry_price', 'stop_loss', 'take_profit', 'shares')
    if any(data.get(k) in (None, '') for k in required):
        return jsonify({"error": "تمام فیلدهای الزامی معامله باید پر شوند."}), 400
    journal = PositionJournal()
    pos = journal.record_trade(
        symbol=str(data['symbol']).strip().upper(),
        entry_price=float(data['entry_price']),
        stop_loss=float(data['stop_loss']),
        take_profit=float(data['take_profit']),
        shares=int(data['shares']),
        entry_date=data.get('entry_date') or None,
        notes=data.get('notes', '')
    )
    return jsonify(pos), 201


@api_bp.route('/journal/check', methods=['GET'])
def check_journal_alerts():
    from agents.position_journal import PositionJournal
    journal = PositionJournal()
    return jsonify(journal.check_alerts())


@api_bp.route('/journal/<trade_id>/close', methods=['POST'])
def close_journal_trade(trade_id):
    from agents.position_journal import PositionJournal
    data = request.get_json() or {}
    exit_price = data.get('exit_price')
    if exit_price in (None, ''):
        return jsonify({"error": "قیمت خروج الزامی است."}), 400
    journal = PositionJournal()
    res = journal.close_position(
        trade_id=trade_id,
        exit_price=float(exit_price),
        exit_reason=data.get('exit_reason', 'MANUAL_CLOSE')
    )
    if res is None:
        return jsonify({"error": "معامله یافت نشد یا قبلاً بسته شده است."}), 404
    return jsonify(res)


@api_bp.route('/backtest', methods=['POST'])
def run_backtest():
    from backtest import BacktestEngine
    from agents.dashboard_config import get_capital, get_risk_pct

    data = request.get_json(silent=True) or {}
    raw_symbols = data.get('symbols', ['AAPL', 'MSFT', 'NVDA'])
    if isinstance(raw_symbols, str):
        symbols = [s.strip().upper() for s in raw_symbols.replace(',', ' ').split() if s.strip()]
    else:
        symbols = [str(s).strip().upper() for s in raw_symbols if str(s).strip()]

    years = int(data.get('years', 5))
    engine = BacktestEngine(account_equity=get_capital(), risk_pct=get_risk_pct())
    results = [engine.run_backtest_symbol(sym, years=years) for sym in symbols]
    return jsonify(results)
