from functools import wraps
from flask import Blueprint, abort, redirect, url_for, flash
from flask_login import login_required, current_user

from app.api.model import Lemma, Comment, db

admin = Blueprint('admin', __name__)


def admin_required(f):
    """要求登录并拥有管理员权限，否则跳转登录或返回 403。"""
    @wraps(f)
    @login_required
    def wrapper(*args, **kwargs):
        if not getattr(current_user, 'is_admin', False):
            abort(403)
        return f(*args, **kwargs)
    return wrapper


@admin.route('/lemma/<int(min=1,max=2147483647):lemma_id>/delete', methods=['POST'])
@admin_required
def delete_lemma(lemma_id):
    lemma = db.get_or_404(Lemma, lemma_id)
    db.session.delete(lemma)
    db.session.commit()
    flash('词条及其评论已删除。', 'success')
    return redirect(url_for('apple.home'), code=303)


@admin.route('/comment/<int(min=1,max=2147483647):comment_id>/delete', methods=['POST'])
@admin_required
def delete_comment(comment_id):
    comment = db.get_or_404(Comment, comment_id)
    title = comment.lemmas.title
    db.session.delete(comment)
    db.session.commit()
    flash('评论已删除。', 'success')
    return redirect(url_for('apple.detail', title=title, _anchor='comments'), code=303)
