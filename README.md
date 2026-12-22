# Sleep Number BLE

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=imclanker&repository=sleepnumber-ble&category=Integration)

A Home Assistant custom integration for **local BLE control** of Sleep Number 360 beds. No cloud connection required - communicates directly with the bed's BAM module over Bluetooth Low Energy.

> [!WARNING]
> This project is in an extreme alpha phase. Use at your own risk.

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

## Features

- **Firmness Control** - Set sleep number (5-100) independently for each side
- **Foundation Position Control** - Adjust head and foot positions (0-100) per side
- **Foundation Presets** - Activate Flat, Zero G, Snore, Read, Watch TV, and Favorite positions per side
- **Underbed Light** - On/off control
- **Auto Discovery** - Automatically discovers Sleep Number beds via BLE service
- **ESPHome BLE Proxy Support** - Works through ESPHome Bluetooth Proxy devices
- **Hardware Detection** - Automatically detects bed capabilities and only creates supported entities

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Click the three dots menu → **Custom repositories**
3. Add this repository URL with category **Integration**
4. Search for "Sleep Number BLE" and install
5. Restart Home Assistant
6. The bed should be automatically discovered

### Manual

1. Copy `custom_components/sleepnumber_ble/` to your HA `config/custom_components/` directory
2. Restart Home Assistant

## Requirements

- Home Assistant 2024.1+
- A Bluetooth adapter accessible to HA (local or [ESPHome Bluetooth Proxy](https://esphome.io/components/bluetooth_proxy.html))
- Sleep Number 360 bed with BAM module

## Entities

| Entity                  | Type           | Description                        |
| ----------------------- | -------------- | ---------------------------------- |
| Firmness Control Left   | Number (5-100) | Sleep number for left side         |
| Firmness Control Right  | Number (5-100) | Sleep number for right side        |
| Head Position Left      | Number (0-100) | Head angle for left side           |
| Head Position Right     | Number (0-100) | Head angle for right side          |
| Foot Position           | Number (0-100) | Foot angle (shared actuator)       |
| Foundation Preset Left  | Select         | Preset position for left side      |
| Foundation Preset Right | Select         | Preset position for right side     |
| Underbed Light          | Light          | On/off control for underbed light  |

> [!NOTE]
> Foundation and light entities are only created when the bed's hardware supports them. Pump-only beds (e.g., 360SIQ01D) will only show firmness controls.

## Foundation Presets

| Preset   | Behavior                                  |
| -------- | ----------------------------------------- |
| Flat     | Lowers selected side's head + shared feet |
| Zero G   | Raises both heads + feet (whole bed)      |
| Snore    | Raises selected side's head slightly      |
| Read     | Reading position (whole bed)              |
| Watch TV | TV watching position (whole bed)          |
| Favorite | Saved favorite position (whole bed)       |

## Known Limitations

- **No push notifications** - The bed is purely request/response. All state must be polled.
- **No bed presence detection** - Presence/occupancy data is not exposed over BLE. The official app sources presence from the Sleep Number cloud API.
- **Preset state** - The bed doesn't report current preset position via BLE. Selectors are fire-and-forget.

## Tested Hardware

| Field        | Value                           |
| ------------ | ------------------------------- |
| Bed          | I8, Flextop King, 360 FlexFit 2 |
| BAM Firmware | 0.4.1d9                         |
| BLE Proxy    | EverythingSmartHome EP1         |

## Protocol Documentation

For full protocol details, see [PROTOCOL.md](docs/PROTOCOL.md).

## AI Disclaimer

AI was used to assist in inspecting how the Android APK handles BLE pairing and communication as well as creating documentation and troubleshooting steps. Python was heavily influenced by the use of AI as well.

## License

MIT License — see [LICENSE](LICENSE) for details.

This project is not affiliated with Sleep Number Corporation. Use at your own risk.
