#    Licensed under the Apache License, Version 2.0 (the "License"); you may
#    not use this file except in compliance with the License. You may obtain
#    a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#    WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#    License for the specific language governing permissions and limitations
#    under the License.

"""Context: context for security/db session."""

from collections.abc import MutableMapping
import copy
import datetime
from typing import TYPE_CHECKING, Any, NamedTuple, Self

from oslo_context import context as oslo_context
from oslo_db.sqlalchemy import enginefacade
from oslo_log import log as logging
from oslo_utils import timeutils
from sqlalchemy import orm

from neutron_lib.policy import _engine as policy_engine

LOG = logging.getLogger(__name__)


class ContextBase(oslo_context.RequestContext):
    """Security context and request information.

    Represents the user taking a given action within the system.
    """

    def __init__(
        self,
        user_id: str | None = None,
        project_id: str | None = None,
        is_admin: bool | None = None,
        timestamp: datetime.datetime | str | None = None,
        project_name: str | None = None,
        user_name: str | None = None,
        is_advsvc: bool | None = None,
        is_service_role: bool | None = None,
        has_global_access: bool = False,
        can_set_project_id: bool = False,
        **kwargs: Any,
    ) -> None:
        # NOTE(jamielennox): We maintain this argument order for tests that
        # pass arguments positionally.

        kwargs.setdefault('project_id', project_id)
        kwargs.setdefault('project_name', project_name)
        self._has_global_access = has_global_access
        self._can_set_project_id = can_set_project_id
        self._is_advsvc = is_advsvc
        self._is_service_role = is_service_role
        super().__init__(
            is_admin=is_admin, user_id=user_id, **kwargs)

        self.user_name = user_name
        self.timestamp = timestamp or timeutils.utcnow()

        if self._is_advsvc is not None:
            LOG.warning(
                "Argument 'is_advsvc' is deprecated since 2026.1 release "
                "(neutron-lib 3.23.0) and will be removed once support for "
                "the old RBAC API policies will be removed from Neutron. "
                "Please use argument 'is_service_role' instead.")
        else:
            # TODO(slaweq): remove this once is_advsvc will be removed and
            # we will rely on is_service_role only
            self._is_advsvc = (self.is_admin or
                               policy_engine.check_is_advsvc(self))

        if self._is_service_role is None:
            self._is_service_role = policy_engine.check_is_service_role(self)

        if self.is_admin is None:
            self.is_admin = policy_engine.check_is_admin(self)
        if not self._has_global_access:
            self._has_global_access = policy_engine.check_has_global_access(
                self)
        if not self._can_set_project_id:
            self._can_set_project_id = policy_engine.check_can_set_project_id(
                self)

    @property
    def is_service_role(self) -> bool:
        # TODO(slaweq): we will not need to check ContextBase._is_advsvc once
        # we will get rid of the old API policies
        return bool(self._is_service_role or self._is_advsvc)

    @property
    def is_advsvc(self) -> bool:
        # TODO(slaweq): this property should be removed once we will get rid
        # of old policy rules and only new, S-RBAC rules will be available as
        # then we will use ContextBase.is_service_role instead
        LOG.warning("Method 'is_advsvc' is deprecated since 2023.2 release "
                    "(neutron-lib 3.8.0) and will be removed once support for "
                    "the old RBAC API policies will be removed from Neutron. "
                    "Please use method 'is_service_role' instead.")
        return self.is_service_role

    @property
    def has_global_access(self) -> bool:
        return self.is_admin or self._has_global_access

    @property
    def can_set_project_id(self) -> bool:
        return (
            self.is_admin or
            self.is_service_role or
            self._can_set_project_id
        )

    def to_dict(self) -> dict[str, Any]:
        context = super().to_dict()
        context.update({
            'user_id': self.user_id,
            'project_id': self.project_id,
            'timestamp': str(self.timestamp),
            'project_name': self.project_name,
            'user_name': self.user_name,
            'has_global_access': self.has_global_access,
            'can_set_project_id': self.can_set_project_id,
        })
        return context

    def to_policy_values(self) -> MutableMapping[str, Any]:
        values = super().to_policy_values()
        values['is_admin'] = self.is_admin
        values['has_global_access'] = self.has_global_access
        values['can_set_project_id'] = self.can_set_project_id

        # NOTE(jamielennox): These are almost certainly unused and non-standard
        # but kept for backwards compatibility. Remove them in Pike
        # (oslo.context from Ocata release already issues deprecation warnings
        # for non-standard keys).
        values['user'] = self.user_id
        values['domain'] = self.domain_id
        values['user_domain'] = self.user_domain_id
        values['project_domain'] = self.project_domain_id
        values['project_name'] = self.project_name
        values['user_name'] = self.user_name

        return values

    @classmethod
    def from_dict(cls, values: dict[str, Any], **kwargs: Any) -> Self:
        cls_obj = super().from_dict(values, **kwargs)
        if values.get('timestamp'):
            cls_obj.timestamp = values['timestamp']
        cls_obj.user_id = values.get('user_id', values.get('user'))
        return cls_obj

    def elevated(self) -> Self:
        """Return a version of this context with admin flag set."""
        context = copy.copy(self)
        context.is_admin = True

        context.roles = list(
            set(context.roles) | {'admin', 'member', 'reader'}
        )

        return context


@enginefacade.transaction_context_provider
class ContextBaseWithSession(ContextBase):
    if TYPE_CHECKING:
        # The enginefacade decorator installs this property at runtime.
        @property
        def session(self) -> orm.Session:
            ...


class _TransactionConstraint(NamedTuple):
    if_revision_match: int
    resource: str
    resource_id: str


class Context(ContextBaseWithSession):
    def __init__(
        self,
        user_id: str | None = None,
        project_id: str | None = None,
        is_admin: bool | None = None,
        timestamp: datetime.datetime | str | None = None,
        project_name: str | None = None,
        user_name: str | None = None,
        is_advsvc: bool | None = None,
        is_service_role: bool | None = None,
        has_global_access: bool = False,
        can_set_project_id: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(
            user_id=user_id,
            project_id=project_id,
            is_admin=is_admin,
            timestamp=timestamp,
            project_name=project_name,
            user_name=user_name,
            is_advsvc=is_advsvc,
            is_service_role=is_service_role,
            has_global_access=has_global_access,
            can_set_project_id=can_set_project_id,
            **kwargs,
        )
        self._session: orm.Session | None = None
        self._txn_constraint: _TransactionConstraint | None = None

    @property
    def session(self) -> orm.Session:
        # TODO(ralonsoh): "Context.session" is provided by
        # "enginefacade.transaction_context_provider" when a new transaction,
        # READER or WRITER, is created. This property is just a temporary fix
        # for those transactions that are not executed inside a transaction.
        # By manually selecting the type of transaction we can speed up the
        # code because by default a writer session is always created, even
        # within read only operations.
        if hasattr(super(), 'session'):
            self._session = super().session
        if self._session is None:
            # Imported here so that using a context does not load the DB API.
            # pylint: disable-next=import-outside-toplevel
            from neutron_lib.db import api as db_api
            self._session = db_api.get_writer_session()
        return self._session

    def set_transaction_constraint(
        self, resource: str, resource_id: str, rev_number: int
    ) -> None:
        """Set a revision constraint to enforce before resource_id is changed.

        :param resource: Collection name of resource (e.g. ports or networks)
        :param resource_id: The primary key ID of the individual resource that
                            should have its revision number matched before
                            allowing the transaction to proceed.
        :param rev_number: The revision_number that the resource should be at.
        """
        self._txn_constraint = _TransactionConstraint(
            if_revision_match=rev_number,
            resource=resource,
            resource_id=resource_id,
        )

    def clear_transaction_constraint(self) -> None:
        self._txn_constraint = None

    def get_transaction_constraint(self) -> _TransactionConstraint | None:
        return self._txn_constraint


def get_admin_context() -> Context:
    # NOTE(slaweq): elevated() method will set is_admin=True but setting it
    # explicity here will avoid checking in policy rules if is_admin should be
    # set to True or not
    return Context(user_id=None,
                   project_id=None,
                   is_admin=True,
                   overwrite=False).elevated()


def get_admin_context_without_session() -> ContextBase:
    # NOTE(slaweq): elevated() method will set is_admin=True but setting it
    # explicity here will avoid checking in policy rules if is_admin should be
    # set to True or not
    return ContextBase(user_id=None, project_id=None, is_admin=True).elevated()
