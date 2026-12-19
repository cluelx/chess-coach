"""Resolve storage from the main application. QA children verify the inherited DB before import."""
import os
from . import paths
from .qa_guard import private
APP=paths.app_root()
if os.environ.get("COACH_TEST_PROFILE"):
    from . import qa_guard
    HOME=qa_guard.HOME or qa_guard.verify()
    DATA=qa_guard.DATA
else:
    HOME=paths.data_root().parent
    DATA=paths.data_root()

def local(*parts):
    if parts and parts[0]=="data":
        root=paths.data_root()
        return private(root,root.joinpath(*parts[1:]))
    if parts and parts[0]=="logs":
        root=paths.logs_dir()
        return private(root,root.joinpath(*parts[1:]))
    root=paths.data_root()/"codebuddy"
    return private(root,root.joinpath(*parts))

def setup():
    for path in (local("sdk"),local("logs","sdk"),local("tmp")):
        path.mkdir(parents=True,exist_ok=True)

def protect_writes():
    if os.environ.get("COACH_TEST_PROFILE"):
        qa_guard.protect_writes()
