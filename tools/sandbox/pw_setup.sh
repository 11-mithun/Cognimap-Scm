#!/bin/bash
# sandbox Chromium recipe (Playwright CDN is blocked): extract Chromium from the npm package
mkdir -p /home/claude/work/pw-scratch && cd /home/claude/work/pw-scratch
[ -f package.json ] || npm init -y > /dev/null 2>&1
npm i @sparticuz/chromium playwright-core lighthouse > /home/claude/work/logs/pw_setup.log 2>&1
node --input-type=module -e "import c from '@sparticuz/chromium'; console.log('CHROMIUM_PATH='+await c.executablePath())" >> /home/claude/work/logs/pw_setup.log 2>&1
echo "PW_SETUP_DONE" >> /home/claude/work/logs/pw_setup.log
