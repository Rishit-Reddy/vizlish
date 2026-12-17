#!/bin/sh
# Start the site. SciLifeLab Serve requires a start script in the working folder.
exec vizlish run app.py \
  --server.port=8501 --server.address=0.0.0.0 --server.headless=true \
  --global.developmentMode=false --browser.gatherUsageStats=false
