# development-skills

Development skills for artificial intelligence assisted engineering: how a
project is specified, built, tested, reviewed and released, written to be
loaded by coding assistants as well as read by people.

Everything ships as one Claude Code plugin, [`sds`](plugins/sds/), from the
marketplace `development-skills`. The plugin holds no skills yet. They
arrive next, and the first release will be `0.1.0`.

## Installation

```
/plugin marketplace add TarikEren/development-skills
/plugin install sds@development-skills
```

Adding the marketplace only makes the plugin available. The second command
installs it.

## Checks

`python3 scripts/check_names.py` fails when a file here names the company the
skills were first written for, or one of its apps: these skills are for any
project. CI runs it on every push and pull request.

## Licence

Copyright (c) 2026 Tarık Eren Tosun, all rights reserved. See
[LICENSE](LICENSE).
