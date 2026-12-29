#!/usr/bin/env python3
"""Generate WordWreath bots with the mid-2026 models (Kimi K3, Qwen3.8 Max)
through the unchanged December generator; only the model table differs."""
import sys, os
sys.path.insert(0, os.path.expanduser('~/llmcomp/scripts'))
import generate_bots as g
g.BOT_MODELS = {'kimik3': 'moonshotai/kimi-k3', 'qwen38': 'qwen/qwen3.8-max-0902'}
g.BOT_LABELS = {'kimik3': 'Kimi K3', 'qwen38': 'Qwen3.8 Max (0902)'}
g.MANUAL_SLUGS = []
sys.argv = ['generate_bots.py', os.path.dirname(os.path.abspath(__file__))] + sys.argv[1:]
g.main()
