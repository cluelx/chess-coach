"""Run the project regression harness with an isolated home and a new evidence path."""
from build import *
import importlib.util
p=SAMPLE/'tools/regression.py';spec=importlib.util.spec_from_file_location('sample_regression',p);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.ROOT=ROOT;(ROOT/'qa').mkdir(exist_ok=True);mod.run()
