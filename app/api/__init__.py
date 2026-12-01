from flask import Blueprint, request, abort, redirect, url_for, flash, render_template
from flask_login import login_user, login_required, logout_user, current_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash

from app.api.model import User, Lemma, Comment, db, utc_now, create_lemma
from app.auth import safe_next, is_default_admin
from app.content import MAX_TITLE_LENGTH, validate_content


api = Blueprint('api', __name__)


def _account_error(template, name, next_url, message, status):
    return render_template(template, name=name, next_url=next_url, form_error=message), status


@api.route('/regist', methods=['POST'])
def registBusiness():
    name = request.form.get('name', '').strip()
    password = request.form.get('password', '')
    next_url = safe_next(request.form.get('next'))
    if not (6 <= len(name) <= 30 and 6 <= len(password) <= 30 and password.strip()):
        return _account_error('register.html', name, next_url,
                              '用户名和密码须为 6–30 个字符，密码不能全为空白。', 422)

    user = User(name=name, password=generate_password_hash(password))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if db.session.scalar(select(User.id).where(User.name == name)) is None:
            raise
        return _account_error('register.html', name, next_url, '该用户名已被使用。', 409)
    login_user(user)
    flash('注册成功，欢迎加入。', 'success')
    return redirect(next_url or url_for('apple.home'), code=303)


@api.route('/login', methods=['POST'])
def loginBusiness():
    name = request.form.get('name', '').strip()
    password = request.form.get('password', '')
    next_url = safe_next(request.form.get('next'))
    if not name or not password or len(name) > 30 or len(password) > 255:
        return _account_error('signin.html', name, next_url, '请输入有效的用户名和密码。', 422)
    user = db.session.scalar(select(User).where(User.name == name))
    if (user and user.password and check_password_hash(user.password, password)
            and not is_default_admin(user)):
        login_user(user)
        return redirect(next_url or url_for('apple.home'), code=303)
    return _account_error('signin.html', name, next_url, '用户名或密码不正确。', 401)


@api.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    return redirect(url_for('apple.home'), code=303)


def _lemma_form_error(lemma, title, content, message, status):
    return render_template('lemma_form.html', lemma=lemma, title=title, content=content,
                           form_error=message), status


def _submitted_lemma():
    lemma_id = request.form.get('lemma_id', type=int)
    if lemma_id is None or not 1 <= lemma_id <= 2_147_483_647:
        abort(400, '请选择有效的词条。')
    return db.get_or_404(Lemma, lemma_id)


@api.route('/add', methods=['POST'])
@login_required
def add():
    title = request.form.get('title', '').strip()
    content, error = validate_content(request.form.get('content', ''))
    if not 1 <= len(title) <= MAX_TITLE_LENGTH:
        error = '词条标题须为 1–40 个字符。'
    if error:
        return _lemma_form_error(None, title, content, error, 422)
    if not create_lemma(title, content):
        return _lemma_form_error(None, title, content, '该标题的词条已存在，请搜索后编辑。', 409)
    flash('词条已发布。', 'success')
    return redirect(url_for('apple.detail', title=title), code=303)


@api.route('/modify', methods=['POST'])
@login_required
def modify():
    lemma = _submitted_lemma()
    content, error = validate_content(request.form.get('content', ''))
    if error:
        return _lemma_form_error(lemma, lemma.title, content, error, 422)
    if lemma.content != content:
        lemma.content = content
        lemma.updated_at = utc_now()
        db.session.commit()
    flash('词条已保存。', 'success')
    return redirect(url_for('apple.detail', title=lemma.title), code=303)


@api.route('/comment', methods=['POST'])
@login_required
def comment():
    from app.route.user import render_detail

    lemma = _submitted_lemma()
    content = request.form.get('content', '').strip()
    if not 1 <= len(content) <= 320:
        return render_detail(lemma, comment_draft=content,
                             comment_error='评论须为 1–320 个字符。'), 422
    db.session.add(Comment(user_id=current_user.id, lemma_id=lemma.id, content=content))
    db.session.commit()
    flash('评论已发布。', 'success')
    return redirect(url_for('apple.detail', title=lemma.title, _anchor='comments'), code=303)


@api.route('/comment/<int(min=1,max=2147483647):comment_id>/delete', methods=['POST'])
@login_required
def delete_comment(comment_id):
    comment = db.get_or_404(Comment, comment_id)
    if comment.user_id != current_user.id:
        abort(403)
    title = comment.lemmas.title
    db.session.delete(comment)
    db.session.commit()
    flash('评论已删除。', 'success')
    return redirect(url_for('apple.detail', title=title, _anchor='comments'), code=303)
