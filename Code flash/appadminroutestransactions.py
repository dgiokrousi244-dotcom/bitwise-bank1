from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import Transaction, Client
from app.utils.audit import log_audit
from datetime import datetime

transactions_bp = Blueprint('transactions', __name__)

@transactions_bp.route('', methods=['GET'])
@jwt_required()
def get_transactions():
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 10, type=int)
    query = Transaction.query
    if request.args.get('type'): query = query.filter_by(type=request.args.get('type'))
    if request.args.get('status'): query = query.filter_by(status=request.args.get('status'))
    if request.args.get('client_id'): query = query.filter_by(client_id=request.args.get('client_id'))
    pag = query.order_by(Transaction.created_at.desc()).paginate(page=page, per_page=limit, error_out=False)
    txs = [{
        'id': t.id, 'client_id': t.client_id, 'type': t.type, 'amount': t.amount,
        'currency': t.currency, 'status': t.status, 'description': t.description,
        'recipient_name': t.recipient_name, 'recipient_iban': t.recipient_iban,
        'blocked_reason': t.blocked_reason, 'created_at': t.created_at.isoformat()
    } for t in pag.items]
    return jsonify({'transactions': txs, 'total': pag.total, 'pages': pag.pages, 'current_page': page}), 200

@transactions_bp.route('/<tx_id>', methods=['GET'])
@jwt_required()
def get_transaction(tx_id):
    t = Transaction.query.get(tx_id)
    if not t: return jsonify({'error': 'Not found'}), 404
    return jsonify({
        'id': t.id, 'client_id': t.client_id, 'type': t.type, 'amount': t.amount,
        'currency': t.currency, 'status': t.status, 'description': t.description,
        'recipient_name': t.recipient_name, 'recipient_iban': t.recipient_iban,
        'blocked_reason': t.blocked_reason, 'created_at': t.created_at.isoformat(),
        'executed_at': t.executed_at.isoformat() if t.executed_at else None
    }), 200

@transactions_bp.route('', methods=['POST'])
@jwt_required()
def create_transaction():
    data = request.get_json()
    if not Client.query.get(data.get('client_id')):
        return jsonify({'error': 'Client not found'}), 404
    t = Transaction(
        client_id=data['client_id'], type=data['type'], amount=data['amount'],
        currency=data.get('currency','EUR'), description=data.get('description',''),
        recipient_name=data.get('recipient_name'), recipient_iban=data.get('recipient_iban'),
        recipient_bic=data.get('recipient_bic')
    )
    db.session.add(t); db.session.commit()
    log_audit('transaction_create', f"Tx #{t.id} created", 'low', 'transaction', t.id)
    return jsonify({'message': 'Created', 'transaction_id': t.id}), 201

@transactions_bp.route('/<tx_id>/<action>', methods=['POST'])
@jwt_required()
def manage_transaction(tx_id, action):
    t = Transaction.query.get(tx_id)
    if not t: return jsonify({'error': 'Not found'}), 404
    data = request.get_json() or {}
    
    if action == 'block':
        if t.status != 'pending': return jsonify({'error': 'Only pending'}), 400
        t.status = 'blocked'; t.blocked_reason = data.get('reason','Blocked')
    elif action == 'unblock':
        if t.status != 'blocked': return jsonify({'error': 'Only blocked'}), 400
        t.status = 'pending'; t.blocked_reason = None
    elif action == 'execute':
        if t.status not in ['pending','blocked']: return jsonify({'error': 'Invalid status'}), 400
        t.status = 'completed'; t.executed_at = datetime.utcnow()
    elif action == 'cancel':
        if t.status in ['completed','cancelled']: return jsonify({'error': 'Already final'}), 400
        t.status = 'cancelled'
    else: return jsonify({'error': 'Invalid action'}), 400
    
    t.updated_at = datetime.utcnow()
    db.session.commit()
    log_audit(f'transaction_{action}', f"Tx #{t.id} {action}ed", 'high' if action=='block' else 'medium', 'transaction', t.id)
    return jsonify({'message': f'{action.capitalize()}ed'}), 200