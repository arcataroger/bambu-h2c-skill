# bambu-h2c

A Claude Code plugin with one skill: field notes and scripts for the Bambu Lab H2C and Bambu Studio. Everything in it was measured on one H2C with 0.8 mm High Flow nozzles.

## Install

In Claude Code:

1. Run `/plugin marketplace add arcataroger/bambu-h2c-skill`.
2. Run `/plugin install bambu-h2c@bambu-h2c`.
3. Install the script dependencies: `pip install paho-mqtt numpy`. The camera tools also need `ffmpeg`, and the live page needs `cloudflared`.

Or copy `skills/bambu-h2c/` into `~/.claude/skills/` to use the skill without the plugin.

## Contents

- `skills/bambu-h2c/SKILL.md`: the rules that matter most, and when to read each reference.
- `references/`: project files, slicing and G-code checks, warping and plastic use, live monitoring, live streaming.
- `scripts/`: project diff, layout reader, grams per G-code feature, a read-only printer status check, and `livestream/stream.py`.

## Live camera and status page

`stream.py` shares the printer's camera and live status as a web page through a Cloudflare quick tunnel. See `references/live-streaming.md`.

1. Turn on Go Live in Bambu Studio's Device tab.
2. Run `BAMBU_IP=<printer address> python skills/bambu-h2c/scripts/livestream/stream.py --title "My printer"`.
3. Send the printed link to your viewers.

## Privacy

No access codes, serial numbers or addresses live in this repo. The scripts read them from Bambu Studio's config or the environment. The live page never receives them.

## License

MIT
