#!/bin/bash

# Codex SessionStart hook.
# Keep the output small: it is injected/displayed at session startup.

printf '%s\n' '=== 前回からの引き継ぎ ==='
if [ -f resources/progress.md ]; then
  cat resources/progress.md
else
  printf '%s\n' '進捗記録なし'
fi

printf '\n%s\n' '=== 残タスク ==='
if [ -f resources/todo.md ]; then
  cat resources/todo.md
else
  printf '%s\n' '残タスクなし'
fi
