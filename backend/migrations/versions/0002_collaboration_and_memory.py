"""Add trip collaboration, photo memories and password reset tokens.

Revision ID: 0002_collaboration_memory
Revises: 0001_trip_workspace
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = '0002_collaboration_memory'
down_revision = '0001_trip_workspace'
branch_labels = None
depends_on = None

def tables():
    return set(inspect(op.get_bind()).get_table_names())

def upgrade():
    existing=tables()
    if 'trip_members' not in existing:
        op.create_table('trip_members',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('trip_id',sa.Integer(),sa.ForeignKey('trips.id'),nullable=False),sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),sa.Column('role',sa.String(16),nullable=False,server_default='editor'),sa.Column('invited_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),sa.Column('created_at',sa.DateTime(),nullable=False),sa.UniqueConstraint('trip_id','user_id',name='uq_trip_member_trip_user'))
        op.create_index('ix_trip_members_trip_id','trip_members',['trip_id']);op.create_index('ix_trip_members_user_id','trip_members',['user_id'])
    if 'trip_invites' not in existing:
        op.create_table('trip_invites',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('trip_id',sa.Integer(),sa.ForeignKey('trips.id'),nullable=False),sa.Column('token',sa.String(96),nullable=False,unique=True),sa.Column('role',sa.String(16),nullable=False,server_default='editor'),sa.Column('created_by',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),sa.Column('expires_at',sa.DateTime(),nullable=False),sa.Column('revoked',sa.Boolean(),nullable=False,server_default=sa.false()))
        op.create_index('ix_trip_invites_trip_id','trip_invites',['trip_id']);op.create_index('ix_trip_invites_token','trip_invites',['token'])
    if 'password_reset_tokens' not in existing:
        op.create_table('password_reset_tokens',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),sa.Column('token_hash',sa.String(64),nullable=False,unique=True),sa.Column('expires_at',sa.DateTime(),nullable=False),sa.Column('used',sa.Boolean(),nullable=False,server_default=sa.false()))
        op.create_index('ix_password_reset_tokens_user_id','password_reset_tokens',['user_id']);op.create_index('ix_password_reset_tokens_token_hash','password_reset_tokens',['token_hash'])
    if 'trip_photos' not in existing:
        op.create_table('trip_photos',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('trip_id',sa.Integer(),sa.ForeignKey('trips.id'),nullable=False),sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id'),nullable=False),sa.Column('filename',sa.String(255),nullable=False),sa.Column('stored_name',sa.String(255),nullable=False,unique=True),sa.Column('content_type',sa.String(40),nullable=False),sa.Column('shared_with_trip',sa.Boolean(),nullable=False,server_default=sa.false()),sa.Column('caption',sa.Text(),nullable=False,server_default=''),sa.Column('created_at',sa.DateTime(),nullable=False))
        op.create_index('ix_trip_photos_trip_id','trip_photos',['trip_id']);op.create_index('ix_trip_photos_user_id','trip_photos',['user_id'])

def downgrade():
    # Preserve user-created data on downgrade; manual retention review is required.
    pass
