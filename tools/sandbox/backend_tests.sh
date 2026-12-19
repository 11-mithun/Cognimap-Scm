#!/bin/bash
# restartable: a step is skipped when its .done marker exists (marker only on success)
L=/home/claude/work/logs
cd /home/claude/work/cognimap-scm/backend
if [ ! -f $L/ruff.done ]; then ruff check . > $L/ruff.log 2>&1 && touch $L/ruff.done; echo "RUFF_EXIT=$?" >> $L/ruff.log; fi
for f in test_pipeline test_api test_ingest_swap test_copilot_ollama test_embed test_llm_check test_config_guard; do
  [ -f $L/$f.done ] && continue
  env -u APP_ENV -u DATABASE_URL -u RATE_ENABLED -u CORS_ORIGINS -u ARTIFACTS_DIR python -m pytest -q tests/$f.py > $L/$f.log 2>&1
  rc=$?; echo "EXIT=$rc" >> $L/$f.log; [ $rc -eq 0 ] && touch $L/$f.done
done
echo finished > $L/backend_tests.finished
