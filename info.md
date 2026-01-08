[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]][license]

[![hacs][hacsbadge]][hacs]
[![Project Maintenance][maintenance-shield]][user_profile]
[![BuyMeCoffee][buymecoffeebadge]][buymecoffee]

[![Discord][discord-shield]][discord]
[![Community Forum][forum-shield]][forum]

**All-in-One Energy Management System (AIO‑EMS)**

Optimize EV charging using PV surplus or energy price forecasts. The integration exposes selects and numbers to control charge mode and targets, plus a time entity for the ECO target time.

**Platforms**

| Platform | Description                                            |
| -------- | ------------------------------------------------------ |
| `select` | EV and battery mode selectors                          |
| `number` | EV target SOC (now / next morning)                     |
| `time`   | ECO latest target time-of-day                          |

![example][exampleimg]

{% if not installed %}

## Installation

1. Click install.
2. In the HA UI go to "Configuration" -> "Integrations" click "+" and search for "AIO‑EMS".

{% endif %}

## Configuration

Configure entity IDs and power limits in `custom_components/aio_ems/config.py` and `const.py` until an options flow is available. See README for required sensors (PV forecast, price forecast, Tesla BLE wallbox/EV entities).

## Credits

This project was generated from [@oncleben31](https://github.com/oncleben31)'s [Home Assistant Custom Component Cookiecutter](https://github.com/oncleben31/cookiecutter-homeassistant-custom-component) template.

Code template was mainly taken from [@Ludeeus](https://github.com/ludeeus)'s [integration_blueprint][integration_blueprint] template

---

[integration_blueprint]: https://github.com/custom-components/integration_blueprint
[buymecoffee]: https://www.buymeacoffee.com/ludeeus
[buymecoffeebadge]: https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg?style=for-the-badge
[commits-shield]: https://img.shields.io/github/commit-activity/y/diemei/aio-ems.svg?style=for-the-badge
[commits]: https://github.com/diemei/aio-ems/commits/main
[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[discord]: https://discord.gg/Qa5fW2R
[discord-shield]: https://img.shields.io/discord/330944238910963714.svg?style=for-the-badge
[exampleimg]: example.png
[forum-shield]: https://img.shields.io/badge/community-forum-brightgreen.svg?style=for-the-badge
[forum]: https://community.home-assistant.io/
[license]: https://github.com/diemei/aio-ems/blob/main/LICENSE
[license-shield]: https://img.shields.io/github/license/diemei/aio-ems.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-%40diemei-blue.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/diemei/aio-ems.svg?style=for-the-badge
[releases]: https://github.com/diemei/aio-ems/releases
[user_profile]: https://github.com/diemei
