from unittest import TestCase, main, mock
from dataclasses import dataclass, field
from Futaba import Util
import usb

##
# Fixtures, stubs, and setup
##

FIXTURE = {
    # What the driver looks for: Futaba's vendor ID and an interrupt IN endpoint
    "endpointAddress": 0x81,
    "endpointAttribute": 0x3,
    "vendorId": 0x1008,
    # A second interrupt IN endpoint, so two stub devices can be told apart
    "otherEndpointAddress": 0x82,
    # An interrupt IN endpoint address that no stub device has
    "unusedEndpointAddress": 0x83,
    # Same endpoint number as "endpointAddress" with the direction bit cleared
    "outEndpointAddress": 0x01,
    "bulkEndpointAttribute": 0x2,
    "otherVendorId": 0x1000
}

@dataclass
class UsbEndpointStub:
    bEndpointAddress: int
    bmAttributes: int = FIXTURE["endpointAttribute"]


@dataclass
class UsbDeviceStub:
    idVendor: int = FIXTURE["vendorId"]
    configurations: list = field(default_factory=list)

    def __iter__(self):
        return iter(self.configurations)


# Normalize device stub generation keeps sanity checks 
def getDeviceStub(
    endpoints: list[UsbEndpointStub] | None = None,
    vendorId: int = FIXTURE["vendorId"]
) -> UsbDeviceStub:
    # 1 list for each layer of the usb.core.Device tree: config -> interface -> endpoint
    # endpoint is a UsbEndpointStub which contains the final "bEndpointAddress" leaf
    return UsbDeviceStub(idVendor=vendorId, configurations=[[endpoints or []]])

def mock_usbCoreFind(devices: list[UsbDeviceStub]):
    return mock.patch("usb.core.find", return_value=devices)


##
# Sanity checks
# If these don't pass then the harness is broken. Fix it before running the suite
#
# INTENT: To guard the suite from inadvertent changes, not to "check out own homework"
#
# RATIONALE: The entire suite is built upon the assumptions checked here. This
# seperates a harness failure from a genuine suite failure.
##
def setUpModule():

    # Check the fixtures
    expectedFixture = {
        # What the driver looks for: Futaba's vendor ID and an interrupt IN endpoint
        "endpointAddress": 0x81,
        "endpointAttribute": 0x3,
        "vendorId": 0x1008,
        # A second interrupt IN endpoint, so two stub devices can be told apart
        "otherEndpointAddress": 0x82,
        # An interrupt IN endpoint address that no stub device has
        "unusedEndpointAddress": 0x83,
        # Same endpoint number as "endpointAddress" with the direction bit cleared
        "outEndpointAddress": 0x01,
        "bulkEndpointAttribute": 0x2,
        "otherVendorId": 0x1000
    }

    for key, expectedValue in expectedFixture.items():
        if key not in FIXTURE:
            raise Exception(f"Suite is broken. FIXTURE is missing the expected key {key}")

        expectedType = type(expectedValue)
        foundValue = FIXTURE[key]
        foundType = type(foundValue)

        if expectedType != foundType :
            raise Exception(f"Suite is broken. FIXTURE[{key}] expected to be of type {expectedType}, found {foundType}")
        if expectedValue != foundValue:
            raise Exception(f"Suite is broken. FIXTURE[{key}] expected to be exactly {expectedValue}, found {foundValue}")

    # Check the stubs
    endpoint = UsbEndpointStub(FIXTURE["endpointAddress"])
    device = getDeviceStub([endpoint])

    if not isinstance(device.idVendor, int):
        raise Exception(f"Suite is broken. UsbDeviceStub.idVendor should be an int. Found {type(device.idVendor)}.")
    if not isinstance(endpoint.bEndpointAddress, int):
        raise Exception(f"Suite is broken. UsbEndpointStub.bEndpointAddress should be an int. Found {type(endpoint.bEndpointAddress)}.")
    if not isinstance(endpoint.bmAttributes, int):
        raise Exception(f"Suite is broken. UsbEndpointStub.bmAttributes should be an int. Found {type(endpoint.bmAttributes)}.")

    if usb.util.endpoint_direction(FIXTURE["endpointAddress"]) != usb.util.ENDPOINT_IN:
        raise Exception(f"Suite is broken. FIXTURE['endpointAddress'] should be an IN endpoint address. Found {FIXTURE['endpointAddress']}.")
    if usb.util.endpoint_direction(FIXTURE["outEndpointAddress"]) != usb.util.ENDPOINT_OUT:
        raise Exception(f"Suite is broken. FIXTURE['outEndpointAddress'] should be an OUT endpoint address. Found {FIXTURE['outEndpointAddress']}.")

    walkedEndpoints = [
        walkedEndpoint
        for config in device
        for interface in config
        for walkedEndpoint in interface
    ]
    if walkedEndpoints != [endpoint]:
        raise Exception(f"Suite is broken. Walking UsbDeviceStub config -> interface -> endpoint should reach its one endpoint. Found {walkedEndpoints}.")

    # Check patches
    with mock_usbCoreFind([device]):
        found = usb.core.find()
        if not isinstance(found, list):
            raise Exception(f"Suite is broken. usb.core.find() should return a list. Found {type(found)}.")

        found = usb.core.find()[0]
        if not isinstance(found, UsbDeviceStub):
            raise Exception(f"Suite is broken. usb.core.find()[0] should be an instance of UsbDeviceStub. Found {type(found)}.")

##
# Parent test class suite for test cases needing stubbed USB
# devices and endpoints
##
class UsbStubTestCase(TestCase):
    def setUp(self):
        self.endpoint = UsbEndpointStub(FIXTURE["endpointAddress"])
        self.device = getDeviceStub([self.endpoint])

        self.otherEndpoint = UsbEndpointStub(FIXTURE["otherEndpointAddress"])
        self.otherDevice = getDeviceStub([self.otherEndpoint])

        self.outEndpoint = UsbEndpointStub(FIXTURE["outEndpointAddress"])
        self.deviceWithOutEndpoint = getDeviceStub([self.outEndpoint])

        self.bulkEndpoint = UsbEndpointStub(
            FIXTURE["endpointAddress"],
            FIXTURE["bulkEndpointAttribute"]
        )
        self.deviceWithBulkEndpoint = getDeviceStub([self.bulkEndpoint])

        self.deviceWithNoEndpoint = getDeviceStub()
        self.deviceWithBothDirections = getDeviceStub([self.outEndpoint, self.endpoint])
        self.otherVendorDevice = getDeviceStub([self.endpoint], FIXTURE["otherVendorId"])
        self.duplicateDevice = getDeviceStub([self.endpoint])

        self.enterContext(mock_usbCoreFind([self.device, self.otherDevice]))


class TestFindInterruptEndpoint(UsbStubTestCase):

    def test_findInterruptEndpoint_returns_endpoint_address(self):
        self.assertEqual(
            Util.findInterruptEndpoint(self.device),
            self.endpoint.bEndpointAddress,
            "findInterruptEndpoint did not return the endpoint address of the provided device"
        )

    def test_findInterruptEndpoint_returns_none_without_endpoints(self):
        self.assertIsNone(
            Util.findInterruptEndpoint(self.deviceWithNoEndpoint),
            "findInterruptEndpoint did not return 'None' when the provided device lacked an endpoint"
        )

    def test_findInterruptEndpoint_ignores_out_endpoint(self):
        self.assertIsNone(
            Util.findInterruptEndpoint(self.deviceWithOutEndpoint),
            "findInterruptEndpoint did not return 'None' when the provided device only had an OUT endpoint"
        )

    def test_findInterruptEndpoint_ignores_non_interrupt_endpoint(self):
        self.assertIsNone(
            Util.findInterruptEndpoint(self.deviceWithBulkEndpoint),
            "findInterruptEndpoint did not return 'None' when the provided device only had a bulk endpoint"
        )

    def test_findInterruptEndpoint_skips_to_interrupt_in_endpoint(self):
        self.assertEqual(
            Util.findInterruptEndpoint(self.deviceWithBothDirections),
            self.endpoint.bEndpointAddress,
            "findInterruptEndpoint did not skip the OUT endpoint to return the interrupt IN endpoint address"
        )


class TestFindEndpointDevice(UsbStubTestCase):

    def test_findEndpointDevice_returns_matching_device(self):
        self.assertIs(
            Util.findEndpointDevice(self.endpoint.bEndpointAddress),
            self.device,
            "findEndpointDevice did not return the device with the provided endpoint"
        )

    def test_findEndpointDevice_returns_none_for_unused_endpoint(self):
        self.assertIsNone(
            Util.findEndpointDevice(FIXTURE["unusedEndpointAddress"]),
            "findEndpointDevice did not return 'None' when no device existed with the provided endpoint"
        )

    def test_findEndpointDevice_returns_none_for_other_vendor(self):
        with mock_usbCoreFind([self.otherVendorDevice]):
            self.assertIsNone(
                Util.findEndpointDevice(self.endpoint.bEndpointAddress),
                "findEndpointDevice did not return 'None' when the only matching device was not a Futaba device"
            )

    def test_findEndpointDevice_returns_none_for_multiple_matches(self):
        with mock_usbCoreFind([self.device, self.duplicateDevice]):
            self.assertIsNone(
                Util.findEndpointDevice(self.endpoint.bEndpointAddress),
                "findEndpointDevice did not return 'None' when more than one device had the provided endpoint"
            )


if __name__ == "__main__":
    main()  # unittest.main
