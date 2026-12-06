"""amqtt plugins for the fallback broker: the same logins and topic rules as the Mosquitto files.

The secret is read from the environment of the broker process (see airq.iot.auth)."""

from __future__ import annotations

from amqtt.contexts import Action, BaseContext
from amqtt.plugins.base import BaseAuthPlugin, BaseTopicPlugin
from amqtt.session import Session

from airq.iot import auth


class RoleAuthPlugin(BaseAuthPlugin):
    """Accept only the six role logins."""

    def __init__(self, context: BaseContext) -> None:
        super().__init__(context)

    async def authenticate(self, *, session: Session) -> bool:
        key = auth.secret()
        if key is None:
            return False
        return auth.check_login(session.username, session.password, key)


class RoleTopicPlugin(BaseTopicPlugin):
    """Allow a role only the topics listed in airq.iot.auth.ROLES."""

    def __init__(self, context: BaseContext) -> None:
        super().__init__(context)

    async def topic_filtering(
        self,
        *,
        session: Session | None = None,
        topic: str | None = None,
        action: Action | None = None,
    ) -> bool:
        user = session.username if session else None
        if not topic or user not in auth.ROLES:
            return False
        if action == Action.PUBLISH:
            return auth.allowed(user, topic, publish=True)
        # SUBSCRIBE checks the filter the client asked for; RECEIVE checks each delivered topic
        return auth.allowed(user, topic, publish=False)
