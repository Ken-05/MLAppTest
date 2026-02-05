from fastapi import FastAPI
import uvicorn

"""Mock Server for initial early tests"""
app = FastAPI()

@app.get("/member_data/{mid}")
def get_mem(mid: str): return []

@app.post("/member_data")
def post_mem(): return {"status": "ok"}

@app.post("/ml/ats/predict")
def pred_ats(): return {"prediction": 0.85}

@app.post("/ml/resp/predict")
def pred_resp(): return {"prediction": 0.12}

@app.post("/offer/assign")
def assign(): return {"offer": "10% Bonus"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)