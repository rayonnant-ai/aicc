#!/usr/bin/env python3
"""Generate WordWreath bots with the Spring 2026 models (Opus 4.7, GPT-5.5)
through the unchanged December generator; only the model table differs."""
import sys, os
sys.path.insert(0, os.path.expanduser('~/llmcomp/scripts'))
import generate_bots as g
g.BOT_MODELS = {'claude47': 'anthropic/claude-opus-4.7', 'gpt55': 'openai/gpt-5.5'}
g.BOT_LABELS = {'claude47': 'Claude Opus 4.7', 'gpt55': 'ChatGPT GPT-5.5'}
g.MANUAL_SLUGS = []
sys.argv = ['generate_bots.py', os.path.dirname(os.path.abspath(__file__))] + sys.argv[1:]
g.main()
