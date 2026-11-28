@echo off
rem Steam launch option:  "<path>\Launch.cmd" %command%
rem Re-applies the font if needed, then starts the game whatever happened.
title Titan Quest font check
call "%~dp0_run.cmd" apply
%*
