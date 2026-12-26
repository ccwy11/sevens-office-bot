@echo off
cd /d "%~dp0.."
echo stop>intake\STOP
echo Stop requested only for this deployment. Active receipts will finish first.
