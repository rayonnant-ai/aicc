#!/usr/bin/env python3
"""Generate WordWreath bots with the Spring 2026 Kimi and Qwen (K2.6, Qwen3.6 Plus)
through the unchanged December generator; only the model table differs."""
import sys, os
sys.path.insert(0, os.path.expanduser('~/llmcomp/scripts'))
import generate_bots as g
g.BOT_MODELS = {'kimi26': 'moonshotai/kimi-k2.6', 'qwen36': 'qwen/qwen3.6-plus'}
g.BOT_LABELS = {'kimi26': 'Kimi K2.6', 'qwen36': 'Qwen3.6 Plus'}
g.MANUAL_SLUGS = []
sys.argv = ['generate_bots.py', os.path.dirname(os.path.abspath(__file__))] + sys.argv[1:]
g.main()
