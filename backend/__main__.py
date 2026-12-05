import uvicorn
uvicorn.run("backend.api.main:app",host="127.0.0.1",port=8000,reload=False)
