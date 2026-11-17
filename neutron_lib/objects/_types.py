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

from typing import Any, Protocol

from oslo_versionedobjects import fields as obj_fields


# defined as a Protocol here since this is a neutron object
class BaseObject(Protocol):
    fields: dict[str, obj_fields.Field[Any]]
    fields_no_update: list[str]

    @classmethod
    def add_extra_filter_name(cls, filter_name: str) -> None:
        ...
