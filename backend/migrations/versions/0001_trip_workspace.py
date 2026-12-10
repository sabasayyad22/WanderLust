"""Add trip workspace fields and persisted memories/reviews.

Revision ID: 0001_trip_workspace
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = '0001_trip_workspace'
down_revision = None
branch_labels = None
depends_on = None

def _columns(table):
    return {c['name'] for c in inspect(op.get_bind()).get_columns(table)}

def _tables():
    return set(inspect(op.get_bind()).get_table_names())

def upgrade():
    tables = _tables()
    if 'users' in tables:
        cols = _columns('users')
        if 'travel_preferences_json' not in cols:
            op.add_column('users', sa.Column('travel_preferences_json', sa.Text(), nullable=False, server_default='{}'))
    if 'trips' in tables:
        cols = _columns('trips')
        additions = [
            ('status', sa.Column('status', sa.String(24), nullable=False, server_default='planning')),
            ('archived', sa.Column('archived', sa.Boolean(), nullable=False, server_default=sa.false())),
            ('trip_preferences_json', sa.Column('trip_preferences_json', sa.Text(), nullable=False, server_default='{}')),
            ('route_json', sa.Column('route_json', sa.Text(), nullable=False, server_default='{}')),
        ]
        for name, column in additions:
            if name not in cols:
                op.add_column('trips', column)
    tables = _tables()
    if 'trip_collection_items' not in tables:
        op.create_table('trip_collection_items',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('trip_id', sa.Integer(), sa.ForeignKey('trips.id'), nullable=False),
            sa.Column('kind', sa.String(24), nullable=False, server_default='favourite'),
            sa.Column('title', sa.String(180), nullable=False),
            sa.Column('description', sa.Text(), nullable=False, server_default=''),
            sa.Column('source_url', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('ix_trip_collection_items_user_id','trip_collection_items',['user_id'])
        op.create_index('ix_trip_collection_items_trip_id','trip_collection_items',['trip_id'])
    if 'trip_reviews' not in tables:
        op.create_table('trip_reviews',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('trip_id', sa.Integer(), sa.ForeignKey('trips.id'), nullable=False, unique=True),
            sa.Column('rating', sa.Integer(), nullable=False),
            sa.Column('feedback_json', sa.Text(), nullable=False, server_default='{}'),
            sa.Column('public', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('ix_trip_reviews_user_id','trip_reviews',['user_id'])
        op.create_index('ix_trip_reviews_trip_id','trip_reviews',['trip_id'])

def downgrade():
    # Intentionally conservative: do not drop user-generated content on downgrade.
    pass
