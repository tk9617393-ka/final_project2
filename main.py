import uvicorn
from fastapi import FastAPI

app = FastAPI(title="智慧社區失物招領系統")

@app.get("/api/health")
def health_check():
    return {"status": "ok", "message": "後端啟動成功"}

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)