import os
from pathlib import Path
import subprocess
import sys
import textwrap


def test_custom_topic_survives_session_close_and_is_scoped_to_owner():
    # Isolate legacy imports/configuration from the other MAS test suites.
    script = textwrap.dedent('''
        from unittest.mock import patch
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.services.topic_service import TopicService
        from app.db.topic_entities import AccountTopicEntity
        from app.db.account_entities import AccountSettingsEntity
        from app.models.topic_models import TopicCreateDTO

        engine = create_engine("sqlite:///:memory:")
        AccountTopicEntity.__table__.create(engine)
        AccountSettingsEntity.__table__.create(engine)
        with Session(engine) as db:
            db.add(AccountSettingsEntity(account_id="owner", source_language="zh-CN", target_language="en-GB"))
            db.commit()
        # Default catalogue seeding is independent of custom topic persistence.
        with patch.object(TopicService, "_TopicService__check_and_init_topics"):
            with Session(engine) as db:
                topic_id = TopicService(db).create_custom_topic(
                    TopicCreateDTO(my_role="Student", ai_role="Chef", topic="Cooking"), "owner")
            with Session(engine) as db:
                service = TopicService(db)
                assert service.get_custom_topic("owner") == [dict(
                    id=topic_id, my_role="Student", ai_role="Chef", topic="Cooking")]
                assert service.get_custom_topic("other") == []
                saved = db.get(AccountTopicEntity, topic_id)
                assert saved.language == "en-US"
                assert saved.created_by == "owner"
    ''')
    env = {**os.environ, "DATABASE_URL": "sqlite:///:memory:", "SQL_ECHO": "false",
           "TOKEN_SECRET": "test-secret", "TOKEN_EXPIRE_TIME": "3600", "PYTHONUTF8": "1"}
    result = subprocess.run([sys.executable, "-c", script],
                            cwd=Path(__file__).resolve().parents[1], env=env,
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
