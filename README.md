# bambu-h2c skill

A Claude skill with field notes and scripts for the Bambu Lab H2C and Bambu Studio. Everything in it was measured on one H2C with 0.8 mm High Flow nozzles.

## Install

1. Copy or clone this folder into `~/.claude/skills/bambu-h2c/`.
2. Install the script dependencies: `pip install paho-mqtt numpy`. The frame grab also needs `ffmpeg`.

## Contents

- `SKILL.md`: the rules that matter most, and when to read each reference.
- `references/`: project files, slicing and G-code checks, warping and plastic use, live monitoring.
- `scripts/`: project diff, layout reader, grams per G-code feature, and a read-only printer status check.

No access codes, serial numbers or addresses live in this repo. The status script reads them from Bambu Studio's config or the environment.
