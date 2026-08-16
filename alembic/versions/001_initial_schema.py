"""Initial schema

Revision ID: 001
Revises: 
Create Date: 2026-08-16 23:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # rules table
    op.create_table(
        'rules',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('keyword', sa.String(length=255), nullable=False),
        sa.Column('dm_message', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_rules_keyword'), 'rules', ['keyword'], unique=False)

    # events table
    op.create_table(
        'events',
        sa.Column('event_id', sa.String(length=255), nullable=False),
        sa.Column('event_type', sa.String(length=100), nullable=False),
        sa.Column('comment_id', sa.String(length=255), nullable=True),
        sa.Column('post_id', sa.String(length=255), nullable=True),
        sa.Column('user_id', sa.String(length=255), nullable=True),
        sa.Column('username', sa.String(length=255), nullable=True),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('processing_status', sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint('event_id')
    )
    op.create_index(op.f('ix_events_comment_id'), 'events', ['comment_id'], unique=False)
    op.create_index(op.f('ix_events_event_type'), 'events', ['event_type'], unique=False)
    op.create_index(op.f('ix_events_processing_status'), 'events', ['processing_status'], unique=False)
    op.create_index(op.f('ix_events_user_id'), 'events', ['user_id'], unique=False)

    # dm_jobs table
    op.create_table(
        'dm_jobs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('rule_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('comment_id', sa.String(length=255), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('dm_id', sa.String(length=255), nullable=True),
        sa.Column('next_retry_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['rule_id'], ['rules.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('rule_id', 'user_id', name='uq_dm_jobs_rule_user')
    )
    op.create_index(op.f('ix_dm_jobs_comment_id'), 'dm_jobs', ['comment_id'], unique=False)
    op.create_index(op.f('ix_dm_jobs_dm_id'), 'dm_jobs', ['dm_id'], unique=False)
    op.create_index(op.f('ix_dm_jobs_next_retry_at'), 'dm_jobs', ['next_retry_at'], unique=False)
    op.create_index(op.f('ix_dm_jobs_rule_id'), 'dm_jobs', ['rule_id'], unique=False)
    op.create_index(op.f('ix_dm_jobs_status'), 'dm_jobs', ['status'], unique=False)
    op.create_index(op.f('ix_dm_jobs_user_id'), 'dm_jobs', ['user_id'], unique=False)

    # duplicate_events table
    op.create_table(
        'duplicate_events',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('rule_id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=255), nullable=False),
        sa.Column('comment_id', sa.String(length=255), nullable=False),
        sa.Column('event_id', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_duplicate_events_comment_id'), 'duplicate_events', ['comment_id'], unique=False)
    op.create_index(op.f('ix_duplicate_events_event_id'), 'duplicate_events', ['event_id'], unique=False)
    op.create_index(op.f('ix_duplicate_events_rule_id'), 'duplicate_events', ['rule_id'], unique=False)
    op.create_index(op.f('ix_duplicate_events_user_id'), 'duplicate_events', ['user_id'], unique=False)

    # api_send_logs table
    op.create_table(
        'api_send_logs',
        sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_api_send_logs_sent_at'), 'api_send_logs', ['sent_at'], unique=False)


def downgrade() -> None:
    op.drop_table('api_send_logs')
    op.drop_table('duplicate_events')
    op.drop_table('dm_jobs')
    op.drop_table('events')
    op.drop_table('rules')
