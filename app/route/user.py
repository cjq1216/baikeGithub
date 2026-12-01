# coding=utf-8
from html import escape

from flask import abort, render_template, Blueprint, url_for, request
from flask_login import login_required
from sqlalchemy import select, update

from app.api.model import Lemma, Comment, db
from app.auth import safe_next
from app.content import MAX_TITLE_LENGTH, clean_content

user = Blueprint(
        'apple',
        __name__
)

@user.route('/home')
def home():
    recent = db.session.scalars(
        select(Lemma).order_by(Lemma.updated_at.desc(), Lemma.id.desc()).limit(6)
    ).all()
    return render_template('home.html', recent=recent)


def _page_arg(name):
    page = request.args.get(name, '1')
    if page.isascii() and page.isdecimal() and len(page) <= 9:
        number = int(page)
        if number > 0:
            return number
    abort(404)


@user.route('/login')
def login():
    return render_template('signin.html', next_url=safe_next(request.args.get('next')))

@user.route('/regist')
def regist():
    return render_template('register.html', next_url=safe_next(request.args.get('next')))

@user.route('/add')
@login_required
def add():
    title = request.args.get('title', '').strip()[:MAX_TITLE_LENGTH]
    return render_template('lemma_form.html', lemma=None, title=title, content='')

@user.route('/search', methods=['GET'])
def search():
    q = request.args.get('q', '').strip()
    if len(q) > MAX_TITLE_LENGTH:
        abort(400, '搜索词最多 40 个字符。')
    pagination = None
    if q:
        query = select(Lemma).where(Lemma.title.contains(q, autoescape=True)).order_by(
            (Lemma.title == q).desc(), Lemma.updated_at.desc(), Lemma.id.desc()
        )
        pagination = db.paginate(query, page=_page_arg('page'), per_page=12)
    return render_template('result.html', q=q, pagination=pagination)

@user.route('/detail', methods=['GET'])
def detail():
    lemma = db.first_or_404(
        select(Lemma).where(Lemma.title == request.args.get('title', '').strip())
    )
    page = _page_arg('comment_page')
    if page == 1:
        db.session.execute(
            update(Lemma).where(Lemma.id == lemma.id).values(view_count=Lemma.view_count + 1)
        )
        db.session.commit()
    return render_detail(lemma, page=page)


def render_detail(lemma, *, page=1, comment_draft='', comment_error=None):
    """渲染词条、关联词条与一页评论；校验失败时保留评论草稿。"""
    comments = db.paginate(
        select(Comment).where(Comment.lemma_id == lemma.id).order_by(
            Comment.time.desc(), Comment.id.desc()
        ),
        page=page, per_page=15,
    )
    related_lemmas = db.session.scalars(
        select(Lemma).where(
            Lemma.id != lemma.id,
            Lemma.content.contains('[[' + escape(lemma.title, quote=False) + ']]', autoescape=True),
        ).order_by(Lemma.updated_at.desc(), Lemma.id.desc()).limit(6)
    ).all()
    return render_template(
        'detail.html', fullcon=lemma, comments=comments, related_lemmas=related_lemmas,
        comment_draft=comment_draft, comment_error=comment_error,
        comment_login_url=url_for(
            'apple.login', next=url_for('apple.detail', title=lemma.title, _anchor='comments')
        ),
    )

@user.route('/modify')
@login_required
def modify():
    lemma = db.first_or_404(
        select(Lemma).where(Lemma.title == request.args.get('title', '').strip())
    )
    return render_template('lemma_form.html', lemma=lemma, title=lemma.title,
                           content=clean_content(lemma.content))
