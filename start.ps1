$root = (Get-Location).Path
Start-Process powershell -ArgumentList '-NoExit','-Command',"Set-Location '$root'; Set-ExecutionPolicy -Scope Process RemoteSigned -Force; .\venv\Scripts\Activate.ps1; python manage.py runserver"
Start-Process powershell -ArgumentList '-NoExit','-Command',"Set-Location '$root\frontend'; npm run dev"
