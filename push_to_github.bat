@echo off
cd /d "c:\Users\Tripurari\Desktop\stocksense"
git init
git remote add origin https://github.com/Supern0vaTJ/StockSense.git
git add .
git commit -m "Initial commit: StockSense AI multi-agent stock analysis platform"
git branch -M main
git push -u origin main
echo Done!