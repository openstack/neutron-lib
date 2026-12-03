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

from neutron_lib.api.definitions import vpn
from neutron_lib.api.definitions import vpn_no_sha1_3des
from neutron_lib.tests.unit.api.definitions import base


class VpnNoSha13desDefinitionTestCase(base.DefinitionBaseTestCase):
    extension_module = vpn_no_sha1_3des
    extension_resources = (vpn.IKE_POLICIES,
                           vpn.IPSEC_POLICIES)
    extension_attributes = ('auth_algorithm', 'encryption_algorithm')
