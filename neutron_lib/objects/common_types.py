# Copyright 2016 OpenStack Foundation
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

from collections.abc import Collection
import itertools
from typing import Any
import uuid

import netaddr
from oslo_serialization import jsonutils
from oslo_versionedobjects import base
from oslo_versionedobjects import fields as obj_fields

from neutron_lib._i18n import _
from neutron_lib import constants as lib_constants
from neutron_lib.db import constants as lib_db_const
from neutron_lib.objects import exceptions as o_exc
from neutron_lib.utils import net as net_utils


class HARouterEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(valid_values=lib_constants.VALID_HA_STATES)


class IPV6ModeEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(valid_values=lib_constants.IPV6_MODES)


class RangeConstrainedInteger(obj_fields.Integer):
    def __init__(self, start: int, end: int) -> None:
        try:
            self._start = int(start)
            self._end = int(end)
        except (TypeError, ValueError) as e:
            raise o_exc.NeutronRangeConstrainedIntegerInvalidLimit(
                start=start, end=end) from e

    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> int:
        if not isinstance(value, int):
            msg = _("Field value %s is not an integer") % value
            raise ValueError(msg)
        if not self._start <= value <= self._end:
            msg = _("Field value %s is invalid") % value
            raise ValueError(msg)
        return super().coerce(obj, attr, value)


class IPNetworkPrefixLen(RangeConstrainedInteger):
    """IP network (CIDR) prefix length custom Enum"""

    def __init__(self) -> None:
        super().__init__(start=0, end=lib_constants.IPv6_BITS)


class IPNetworkPrefixLenField(obj_fields.AutoTypedField[int]):
    AUTO_TYPE = IPNetworkPrefixLen()


# TODO(stephenfin): This returns int | str, but it would be better if it
# returned either 'str' or 'int | tuple[int, int]'
class PortRanges(obj_fields.FieldType[int | str]):
    @staticmethod
    def _is_port_acceptable(port: int) -> bool:
        start = lib_constants.PORT_RANGE_MIN
        end = lib_constants.PORT_RANGE_MAX
        return start <= port <= end

    def get_schema(self) -> dict[str, Any]:
        return {'type': ['string', 'integer']}

    def _validate_port(self, attr: str, value: int) -> None:
        if self._is_port_acceptable(value):
            return
        raise ValueError(
            _('The port %(value)s does not respect the '
              'range (%(min)s, %(max)s) in field %(attr)s')
            % {'attr': attr,
               'value': value,
               'min': lib_constants.PORT_RANGE_MIN,
               'max': lib_constants.PORT_RANGE_MAX})

    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> int | str:
        if isinstance(value, int):
            self._validate_port(attr, value)
            return value
        if isinstance(value, str):
            if value.isnumeric():
                self._validate_port(attr, int(value))
                return value
            values = value.split(':')
            if len(values) == 2:
                start, end = list(map(int, values))
                if start > end:
                    raise ValueError(
                        _('The first port %(start)s must be less or equals '
                          'than the second port %(end)s of the port range '
                          'configuration %(value)s'
                          'in field %(attr)s.') % {
                            'attr': attr,
                            'value': value,
                            'start': start,
                            'end': end})
                self._validate_port(attr, start)
                self._validate_port(attr, end)
                return value
            raise ValueError(
                _('The field %(attr)s must be in the format PORT_RANGE or'
                  'PORT_RANGE:PORT_RANGE (two numeric values separated '
                  'by a colon), and PORT_RANGE must be a numeric '
                  'value and respect the range '
                  '(%(min)s, %(max)s).') % {
                    'attr': attr,
                    'min': lib_constants.PORT_RANGE_MIN,
                    'max': lib_constants.PORT_RANGE_MAX})
        raise ValueError(
            _('An string/int PORT_RANGE or a string with '
              'PORT_RANGE:PORT_RANGE format is '
              'expected in field %(attr)s, not a %(type)s') % {
                'attr': attr, 'type': value})


class PortRangesField(obj_fields.AutoTypedField[int | str]):
    AUTO_TYPE = PortRanges()


class PortRange(RangeConstrainedInteger):
    def __init__(self, start: int = lib_constants.PORT_RANGE_MIN) -> None:
        super().__init__(start=start, end=lib_constants.PORT_RANGE_MAX)


class PortRangeField(obj_fields.AutoTypedField[int]):
    AUTO_TYPE = PortRange()


class PortRangeWith0Field(obj_fields.AutoTypedField[int]):
    AUTO_TYPE = PortRange(start=0)


class VlanIdRange(RangeConstrainedInteger):
    def __init__(self) -> None:
        super().__init__(
            start=lib_constants.MIN_VLAN_TAG, end=lib_constants.MAX_VLAN_TAG
        )


class VlanIdRangeField(obj_fields.AutoTypedField[int]):
    AUTO_TYPE = VlanIdRange()


class ListOfIPNetworksField(
    obj_fields.AutoTypedField[list[netaddr.IPNetwork]]
):
    AUTO_TYPE = obj_fields.List(obj_fields.IPNetwork())


class SetOfUUIDsField(obj_fields.AutoTypedField[set[str]]):
    AUTO_TYPE = obj_fields.Set(obj_fields.UUID())


class DomainName(obj_fields.String):
    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> str:
        if not isinstance(value, str):
            msg = _("Field value %s is not a string") % value
            raise ValueError(msg)
        if len(value) > lib_db_const.FQDN_FIELD_SIZE:
            msg = _("Domain name %s is too long") % value
            raise ValueError(msg)
        return super().coerce(obj, attr, value)


class DomainNameField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = DomainName()


class IntegerEnum(obj_fields.Integer):
    def __init__(self, valid_values: Collection[int] | None = None) -> None:
        if not valid_values:
            msg = _("No possible values specified")
            raise ValueError(msg)
        for value in valid_values:
            if not isinstance(value, int):
                msg = _("Possible value %s is not an integer") % value
                raise ValueError(msg)
        self._valid_values = valid_values
        super().__init__()

    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> int:
        if not isinstance(value, int):
            msg = _("Field value %s is not an integer") % value
            raise ValueError(msg)
        if value not in self._valid_values:
            msg = (
                _("Field value %(value)s is not in the list "
                  "of valid values: %(values)s") %
                {'value': value, 'values': self._valid_values}
            )
            raise ValueError(msg)
        return super().coerce(obj, attr, value)


class IPVersionEnum(IntegerEnum):
    """IP version integer Enum"""

    def __init__(self) -> None:
        super().__init__(valid_values=lib_constants.IP_ALLOWED_VERSIONS)


class IPVersionEnumField(obj_fields.AutoTypedField[int]):
    AUTO_TYPE = IPVersionEnum()


class DscpMark(IntegerEnum):
    def __init__(self, valid_values: Collection[int] | None = None) -> None:
        super().__init__(valid_values=lib_constants.VALID_DSCP_MARKS)


class DscpMarkField(obj_fields.AutoTypedField[int]):
    AUTO_TYPE = DscpMark()


class FlowDirectionEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(valid_values=lib_constants.VALID_DIRECTIONS)


class FlowDirectionAndAnyEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(
        valid_values=lib_constants.VALID_DIRECTIONS_AND_ANY)


class IpamAllocationStatusEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(
        valid_values=lib_constants.VALID_IPAM_ALLOCATION_STATUSES)


class EtherTypeEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(valid_values=lib_constants.VALID_ETHERTYPES)


class IpProtocolEnum(obj_fields.Enum):
    """IP protocol number Enum"""

    def __init__(self) -> None:
        super().__init__(
            valid_values=list(
                itertools.chain(
                    lib_constants.IP_PROTOCOL_MAP.keys(),
                    [str(v) for v in range(256)]
                )
            ),
        )


class PortBindingStatusEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(
        valid_values=lib_constants.PORT_BINDING_STATUSES)


class IpProtocolEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = IpProtocolEnum()


class MACAddress(obj_fields.FieldType[netaddr.EUI]):
    """MACAddress custom field.

    This custom field is different from the one provided by
    oslo.versionedobjects library: it uses netaddr.EUI type instead of strings.
    """

    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> netaddr.EUI:
        if not isinstance(value, netaddr.EUI):
            msg = _("Field value %s is not a netaddr.EUI") % value
            raise ValueError(msg)
        return super().coerce(obj, attr, value)

    def to_primitive(
        self, obj: base.VersionedObject, attr: str, value: netaddr.EUI
    ) -> object:
        return str(value)

    def from_primitive(
        self, obj: base.VersionedObject, attr: str, value: object
    ) -> netaddr.EUI:
        try:
            return net_utils.AuthenticEUI(value)
        except Exception as e:
            msg = _("Field value %s is not a netaddr.EUI") % value
            raise ValueError(msg) from e

    def get_schema(self) -> dict[str, Any]:
        return {'type': 'string'}


class MACAddressField(obj_fields.AutoTypedField[netaddr.EUI]):
    AUTO_TYPE = MACAddress()


class DictOfMiscValues(obj_fields.FieldType[dict[str, object]]):
    """DictOfMiscValues custom field

    This custom field is handling dictionary with miscellaneous value types,
    including integer, float, boolean and list and nested dictionaries.
    """

    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> dict[str, object]:
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            try:
                result = jsonutils.loads(value)
            except Exception as e:
                msg = _("Field value %s is not stringified JSON") % value
                raise ValueError(msg) from e
            if isinstance(result, dict):
                return result
        msg = (_("Field value %s is not type of dict or stringified JSON")
               % value)
        raise ValueError(msg)

    def from_primitive(
        self, obj: base.VersionedObject, attr: str, value: Any
    ) -> dict[str, object]:
        return self.coerce(obj, attr, value)

    # FIXME(stephenfin): The o.vo contract says that this should return a
    # dict (i.e. the unserialized form of self) rather than a string
    def to_primitive(
        self, obj: base.VersionedObject, attr: str, value: dict[str, object]
    ) -> str:
        return jsonutils.dumps(value)

    def stringify(self, value: dict[str, object]) -> str:
        return jsonutils.dumps(value)

    def get_schema(self) -> dict[str, Any]:
        return {'type': 'object'}


class DictOfMiscValuesField(obj_fields.AutoTypedField[dict[str, object]]):
    AUTO_TYPE = DictOfMiscValues()


class ListOfDictOfMiscValuesField(
    obj_fields.AutoTypedField[list[dict[str, object]]]
):
    AUTO_TYPE = obj_fields.List(DictOfMiscValues())


class IPNetwork(obj_fields.FieldType[netaddr.IPNetwork]):
    """IPNetwork custom field.

    This custom field is different from the one provided by
    oslo.versionedobjects library: it does not reset string representation for
    the field.
    """

    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> netaddr.IPNetwork:
        if not isinstance(value, netaddr.IPNetwork):
            msg = _("Field value %s is not a netaddr.IPNetwork") % value
            raise ValueError(msg)
        return super().coerce(obj, attr, value)

    def to_primitive(
        self, obj: base.VersionedObject, attr: str, value: netaddr.IPNetwork
    ) -> object:
        return str(value)

    def from_primitive(
        self, obj: base.VersionedObject, attr: str, value: object
    ) -> netaddr.IPNetwork:
        try:
            return net_utils.AuthenticIPNetwork(value)
        except Exception as e:
            msg = _("Field value %s is not a netaddr.IPNetwork") % value
            raise ValueError(msg) from e

    def get_schema(self) -> dict[str, Any]:
        return {'type': 'string'}


class IPNetworkField(obj_fields.AutoTypedField[netaddr.IPNetwork]):
    AUTO_TYPE = IPNetwork()


class UUID(obj_fields.UUID):
    def coerce(
        self, obj: base.VersionedObject | None, attr: str, value: Any
    ) -> str:
        uuid.UUID(str(value))
        return str(value)


class UUIDField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = UUID()


class FloatingIPStatusEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(
        valid_values=lib_constants.VALID_FLOATINGIP_STATUS)


class RouterStatusEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(
        valid_values=lib_constants.VALID_ROUTER_STATUS)


class NetworkSegmentRangeNetworkTypeEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(
        valid_values=lib_constants.NETWORK_SEGMENT_RANGE_TYPES)


class NumaAffinityPoliciesEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(valid_values=lib_constants.PORT_NUMA_POLICIES)


class PortHardwareOffloadTypeEnumField(obj_fields.AutoTypedField[str]):
    AUTO_TYPE = obj_fields.Enum(valid_values=lib_constants.VALID_HWOL_TYPES)
