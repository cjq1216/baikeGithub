from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import backref

db = SQLAlchemy()


def utc_now() -> datetime:
    """Return UTC without tzinfo for the existing MySQL DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model, UserMixin):

    __tablename__= 'user'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(30), unique=True)
    password = db.Column(db.String(255))
    is_admin = db.Column(db.Boolean, default=False)
    comments = db.relationship(
        'Comment',
        backref=backref('author', lazy='joined'),
        cascade='all, delete-orphan',
    )

    def __str__(self):
        return '用户<id:%s, 姓名:%s>' % (self.id, self.name)

    def __init__(self, name = None, password = None, is_admin = None ):
        self.name = name
        self.password = password
        self.is_admin = is_admin if is_admin is not None else False

class Lemma(db.Model):

    __tablename__= 'lemma'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(40), unique=True, nullable=False)
    content = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    view_count = db.Column(db.Integer, default=0, nullable=False, server_default='0')
    comments = db.relationship(
        'Comment',
        backref='lemmas',
        lazy='dynamic',
        cascade='all, delete-orphan',
    )

    def __str__(self):
        return '词条<title:%s, contet:%s>' % (self.title, self.content)

    def __init__(self, title = None, content = None ):
        self.title = title
        self.content =content

class Comment(db.Model):

    __tablename__= 'comment'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    lemma_id = db.Column(db.Integer, db.ForeignKey('lemma.id'), nullable=False)
    content = db.Column(db.String(320))
    time = db.Column(db.DateTime, default=utc_now)

    def __str__(self):
        snippet = (self.content or '')[:20]
        return '评论<%s>' % (snippet)

    def __init__(self, user_id=None, lemma_id=None, content=None):
        self.user_id = user_id
        self.lemma_id = lemma_id
        self.content = content


def create_lemma(title, content):
    """发布词条；标题唯一索引兜底并发查重，返回 False 表示标题已存在。"""
    db.session.add(Lemma(title=title, content=content))
    try:
        db.session.commit()
        return True
    except IntegrityError:
        db.session.rollback()
        return False
