from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, validator
from typing import Optional, List, Dict, Any
import httpx
import asyncio
import os
from datetime import datetime, timedelta
from collections import defaultdict
import uuid
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = FastAPI(
    title="DEX Aggregator with Cross-Chain Swap",
    description="Decentralized Exchange Aggregator using 0x Protocol API",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB setup
client = None
db = None

# 0x Protocol Client with Mock Support
class ZeroXClient:
    def __init__(self):
        self.base_url = "https://api.0x.org"
        self.api_key = os.getenv("ZERO_X_API_KEY")
        self.use_mock = not self.api_key or self.api_key == "demo-key"
        self.headers = {
            "0x-api-key": self.api_key or "demo-key",
            "0x-version": "v2",
            "Content-Type": "application/json"
        }
        self.timeout = httpx.Timeout(30.0)
        self.rate_limiter = RateLimiter()
        
    async def _make_request(self, method: str, endpoint: str, chain_id: str, params: Optional[Dict] = None):
        """Make rate-limited request to 0x API or return mock data"""
        if self.use_mock:
            return await self._get_mock_response(endpoint, chain_id, params)
            
        await self.rate_limiter.acquire(chain_id)
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.request(
                    method=method,
                    url=f"{self.base_url}{endpoint}",
                    headers=self.headers,
                    params=params
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    raise HTTPException(status_code=429, detail="Rate limit exceeded")
                raise HTTPException(status_code=e.response.status_code, detail=f"API Error: {e.response.text}")
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")
                
    async def _get_mock_response(self, endpoint: str, chain_id: str, params: Optional[Dict] = None):
        """Generate mock responses for testing without API key"""
        if "/price" in endpoint:
            return self._mock_price_response(chain_id, params)
        elif "/quote" in endpoint:
            return self._mock_quote_response(chain_id, params)
        else:
            return {"message": "Mock mode active - no real API calls made"}
            
    def _mock_price_response(self, chain_id: str, params: Optional[Dict] = None):
        """Mock price response for testing"""
        sell_amount = params.get("sellAmount") if params else "1000000000000000000"  # 1 ETH
        buy_amount = params.get("buyAmount") if params else "1800000000"  # 1800 USDC
        
        return {
            "chainId": chain_id,
            "price": "1800.00",
            "guaranteedPrice": "1798.20",
            "buyAmount": buy_amount,
            "sellAmount": sell_amount,
            "sources": [
                {"name": "Uniswap_V3", "proportion": "0.45"},
                {"name": "SushiSwap", "proportion": "0.35"},
                {"name": "Balancer_V2", "proportion": "0.20"}
            ],
            "estimatedGas": "120000",
            "gasPrice": "35000000000",
            "protocolFee": "0",
            "minimumProtocolFee": "0",
            "buyTokenAddress": params.get("buyToken") if params else "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
            "sellTokenAddress": params.get("sellToken") if params else "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
            "allowanceTarget": "0xdef1c0ded9bec7f1a1670819833240f027b25eff"
        }
        
    def _mock_quote_response(self, chain_id: str, params: Optional[Dict] = None):
        """Mock quote response for testing"""
        sell_amount = params.get("sellAmount") if params else "1000000000000000000"  # 1 ETH
        buy_amount = params.get("buyAmount") if params else "1800000000"  # 1800 USDC
        
        return {
            "chainId": chain_id,
            "price": "1800.00",
            "guaranteedPrice": "1798.20",
            "buyAmount": buy_amount,
            "sellAmount": sell_amount,
            "sources": [
                {"name": "Uniswap_V3", "proportion": "0.45"},
                {"name": "SushiSwap", "proportion": "0.35"},
                {"name": "Balancer_V2", "proportion": "0.20"}
            ],
            "estimatedGas": "120000",
            "gasPrice": "35000000000",
            "protocolFee": "0",
            "minimumProtocolFee": "0",
            "buyTokenAddress": params.get("buyToken") if params else "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
            "sellTokenAddress": params.get("sellToken") if params else "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
            "allowanceTarget": "0xdef1c0ded9bec7f1a1670819833240f027b25eff",
            "to": "0xdef1c0ded9bec7f1a1670819833240f027b25eff",
            "data": "0xmock_data_for_testing_1234567890abcdef",
            "value": "0",
            "gas": "120000"
        }

# Rate Limiter
class RateLimiter:
    def __init__(self, requests_per_second: int = 10):
        self.requests_per_second = requests_per_second
        self.requests = defaultdict(list)
        
    async def acquire(self, chain_id: str):
        """Acquire rate limit token for specified chain"""
        now = datetime.now()
        cutoff = now - timedelta(seconds=1)
        
        # Clean old requests
        self.requests[chain_id] = [
            req_time for req_time in self.requests[chain_id]
            if req_time > cutoff
        ]
        
        # Check if we need to wait
        if len(self.requests[chain_id]) >= self.requests_per_second:
            wait_time = 1.0 - (now - self.requests[chain_id][0]).total_seconds()
            if wait_time > 0:
                await asyncio.sleep(wait_time)
        
        self.requests[chain_id].append(datetime.now())

# Chain Configuration
class ChainConfig:
    def __init__(self, chain_id: str, name: str, native_token: str, explorer: str, rpc_url: str):
        self.chain_id = chain_id
        self.name = name
        self.native_token = native_token
        self.explorer = explorer
        self.rpc_url = rpc_url

SUPPORTED_CHAINS = {
    "ethereum": ChainConfig("1", "Ethereum", "ETH", "https://etherscan.io", os.getenv("ETHEREUM_RPC_URL", "")),
    "polygon": ChainConfig("137", "Polygon", "MATIC", "https://polygonscan.com", os.getenv("POLYGON_RPC_URL", "")),
    "bsc": ChainConfig("56", "BSC", "BNB", "https://bscscan.com", os.getenv("BSC_RPC_URL", "")),
    "arbitrum": ChainConfig("42161", "Arbitrum", "ETH", "https://arbiscan.io", os.getenv("ARBITRUM_RPC_URL", "")),
    "optimism": ChainConfig("10", "Optimism", "ETH", "https://optimistic.etherscan.io", os.getenv("OPTIMISM_RPC_URL", ""))
}

# Pydantic Models
class PriceRequest(BaseModel):
    sell_token: str
    buy_token: str
    sell_amount: Optional[str] = None
    buy_amount: Optional[str] = None
    slippage_bps: Optional[int] = 100
    
    @validator('sell_token', 'buy_token')
    def validate_token_address(cls, v):
        if v.lower() == "eth":
            return "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
        if not v.startswith('0x') or len(v) != 42:
            raise ValueError('Invalid token address format')
        return v.lower()

class QuoteRequest(BaseModel):
    sell_token: str
    buy_token: str
    sell_amount: Optional[str] = None
    buy_amount: Optional[str] = None
    taker: str
    slippage_bps: Optional[int] = 100
    
    @validator('sell_token', 'buy_token')
    def validate_token_address(cls, v):
        if v.lower() == "eth":
            return "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
        if not v.startswith('0x') or len(v) != 42:
            raise ValueError('Invalid token address format')
        return v.lower()

class SwapTransaction(BaseModel):
    id: str
    chain: str
    from_token: str
    to_token: str
    amount: str
    tx_hash: Optional[str] = None
    status: str = "pending"
    created_at: datetime

class WalletConnection(BaseModel):
    wallet_address: str
    chain: str
    connected_at: datetime
    disconnected_at: Optional[datetime] = None
    is_active: bool = True

# Global client instance
zero_x_client = ZeroXClient()

@app.on_event("startup")
async def startup_db_client():
    global client, db
    mongo_url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
    client = AsyncIOMotorClient(mongo_url)
    db = client.dex_aggregator

@app.on_event("shutdown")
async def shutdown_db_client():
    if client:
        client.close()

@app.get("/")
async def root():
    return {
        "message": "DEX Aggregator with Cross-Chain Swap",
        "version": "1.0.0",
        "supported_chains": list(SUPPORTED_CHAINS.keys())
    }

@app.get("/api/health")
async def health_check():
    return {
        "status": "healthy",
        "chains": list(SUPPORTED_CHAINS.keys()),
        "api_key_configured": bool(os.getenv("ZERO_X_API_KEY"))
    }

@app.get("/api/chains")
async def get_supported_chains():
    """Get list of supported blockchain networks"""
    chains = {}
    for key, config in SUPPORTED_CHAINS.items():
        chains[key] = {
            "chain_id": config.chain_id,
            "name": config.name,
            "native_token": config.native_token,
            "explorer": config.explorer
        }
    return chains

@app.post("/api/price/{chain_name}")
async def get_price_quote(chain_name: str, request: PriceRequest):
    """Get indicative price quote for token swap"""
    if chain_name not in SUPPORTED_CHAINS:
        raise HTTPException(status_code=400, detail=f"Unsupported chain: {chain_name}")
    
    chain_config = SUPPORTED_CHAINS[chain_name]
    
    params = {
        "chainId": chain_config.chain_id,
        "sellToken": request.sell_token,
        "buyToken": request.buy_token,
        "slippageBps": request.slippage_bps
    }
    
    if request.sell_amount:
        params["sellAmount"] = request.sell_amount
    elif request.buy_amount:
        params["buyAmount"] = request.buy_amount
    else:
        raise HTTPException(status_code=400, detail="Either sell_amount or buy_amount must be specified")
    
    try:
        response = await zero_x_client._make_request(
            "GET",
            "/swap/allowance-holder/price",
            chain_config.chain_id,
            params=params
        )
        
        # Add chain info to response
        response["chain"] = chain_name
        response["chain_id"] = chain_config.chain_id
        
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get price quote: {str(e)}")

@app.post("/api/quote/{chain_name}")
async def get_swap_quote(chain_name: str, request: QuoteRequest):
    """Get firm quote for token swap with transaction data"""
    if chain_name not in SUPPORTED_CHAINS:
        raise HTTPException(status_code=400, detail=f"Unsupported chain: {chain_name}")
    
    chain_config = SUPPORTED_CHAINS[chain_name]
    
    params = {
        "chainId": chain_config.chain_id,
        "sellToken": request.sell_token,
        "buyToken": request.buy_token,
        "taker": request.taker,
        "slippageBps": request.slippage_bps
    }
    
    if request.sell_amount:
        params["sellAmount"] = request.sell_amount
    elif request.buy_amount:
        params["buyAmount"] = request.buy_amount
    else:
        raise HTTPException(status_code=400, detail="Either sell_amount or buy_amount must be specified")
    
    try:
        response = await zero_x_client._make_request(
            "GET",
            "/swap/allowance-holder/quote",
            chain_config.chain_id,
            params=params
        )
        
        # Add chain info to response
        response["chain"] = chain_name
        response["chain_id"] = chain_config.chain_id
        
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get swap quote: {str(e)}")

@app.get("/api/tokens/{chain_name}")
async def get_popular_tokens(chain_name: str):
    """Get popular tokens for a specific chain"""
    if chain_name not in SUPPORTED_CHAINS:
        raise HTTPException(status_code=400, detail=f"Unsupported chain: {chain_name}")
    
    # Popular tokens for each chain
    popular_tokens = {
        "ethereum": [
            {"symbol": "ETH", "name": "Ethereum", "address": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "decimals": 18},
            {"symbol": "USDC", "name": "USD Coin", "address": "0xa0b86a33e6c2a9c5b9b7ff0adf7f8b5a4a3b3e9c", "decimals": 6},
            {"symbol": "USDT", "name": "Tether USD", "address": "0xdac17f958d2ee523a2206206994597c13d831ec7", "decimals": 6},
            {"symbol": "WETH", "name": "Wrapped Ethereum", "address": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "decimals": 18},
            {"symbol": "DAI", "name": "Dai Stablecoin", "address": "0x6b175474e89094c44da98b954eedeac495271d0f", "decimals": 18}
        ],
        "polygon": [
            {"symbol": "MATIC", "name": "Polygon", "address": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "decimals": 18},
            {"symbol": "USDC", "name": "USD Coin", "address": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "decimals": 6},
            {"symbol": "USDT", "name": "Tether USD", "address": "0xc2132d05d31c914a87c6611c10748aeb04b58e8f", "decimals": 6},
            {"symbol": "WETH", "name": "Wrapped Ethereum", "address": "0x7ceb23fd6c492e00a63e7b45fb0ccca3ec9d6ac2", "decimals": 18}
        ],
        "bsc": [
            {"symbol": "BNB", "name": "Binance Coin", "address": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "decimals": 18},
            {"symbol": "USDT", "name": "Tether USD", "address": "0x55d398326f99059ff775485246999027b3197955", "decimals": 18},
            {"symbol": "BUSD", "name": "Binance USD", "address": "0xe9e7cea3dedca5984780bafc599bd69add087d56", "decimals": 18},
            {"symbol": "WBNB", "name": "Wrapped BNB", "address": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c", "decimals": 18}
        ],
        "arbitrum": [
            {"symbol": "ETH", "name": "Ethereum", "address": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "decimals": 18},
            {"symbol": "USDC", "name": "USD Coin", "address": "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8", "decimals": 6},
            {"symbol": "USDT", "name": "Tether USD", "address": "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9", "decimals": 6},
            {"symbol": "WETH", "name": "Wrapped Ethereum", "address": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1", "decimals": 18}
        ],
        "optimism": [
            {"symbol": "ETH", "name": "Ethereum", "address": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", "decimals": 18},
            {"symbol": "USDC", "name": "USD Coin", "address": "0x7f5c764cbc14f9669b88837ca1490cca17c31607", "decimals": 6},
            {"symbol": "USDT", "name": "Tether USD", "address": "0x94b008aa00579c1307b0ef2c499ad98a8ce58e58", "decimals": 6},
            {"symbol": "WETH", "name": "Wrapped Ethereum", "address": "0x4200000000000000000000000000000000000006", "decimals": 18}
        ]
    }
    
    return popular_tokens.get(chain_name, [])

@app.post("/api/transactions")
async def save_transaction(transaction: SwapTransaction):
    """Save swap transaction to database"""
    try:
        transaction_dict = transaction.dict()
        transaction_dict["created_at"] = datetime.utcnow()
        result = await db.transactions.insert_one(transaction_dict)
        return {"id": str(result.inserted_id), "status": "saved"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save transaction: {str(e)}")

@app.get("/api/transactions")
async def get_transactions(limit: int = Query(50, le=100)):
    """Get recent swap transactions"""
    try:
        cursor = db.transactions.find().sort("created_at", -1).limit(limit)
        transactions = await cursor.to_list(length=limit)
        
        # Convert ObjectId to string
        for tx in transactions:
            tx["_id"] = str(tx["_id"])
        
        return transactions
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get transactions: {str(e)}")

@app.post("/api/wallet/connect")
async def save_wallet_connection(wallet_connection: WalletConnection):
    """Save wallet connection to database"""
    try:
        connection_dict = wallet_connection.dict()
        connection_dict["connected_at"] = datetime.utcnow()
        connection_dict["is_active"] = True
        result = await db.wallet_connections.insert_one(connection_dict)
        return {"id": str(result.inserted_id), "status": "connected"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save wallet connection: {str(e)}")

@app.post("/api/wallet/disconnect")
async def disconnect_wallet(wallet_address: str):
    """Disconnect wallet by marking as inactive"""
    try:
        result = await db.wallet_connections.update_many(
            {"wallet_address": wallet_address, "is_active": True},
            {"$set": {"is_active": False, "disconnected_at": datetime.utcnow()}}
        )
        return {"status": "disconnected", "modified_count": result.modified_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to disconnect wallet: {str(e)}")

@app.get("/api/wallet/connections")
async def get_active_wallet_connections():
    """Get all active wallet connections"""
    try:
        cursor = db.wallet_connections.find({"is_active": True})
        connections = await cursor.to_list(length=100)
        
        # Convert ObjectId to string
        for conn in connections:
            conn["_id"] = str(conn["_id"])
        
        return connections
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get wallet connections: {str(e)}")

@app.delete("/api/wallet/connections")
async def delete_wallet_connections(wallet_address: str = Query(..., description="Wallet address to delete connections for")):
    """Permanently delete wallet connections from database"""
    try:
        result = await db.wallet_connections.delete_many({"wallet_address": wallet_address})
        return {"status": "deleted", "deleted_count": result.deleted_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete wallet connections: {str(e)}")

@app.get("/api/compare/{chain_name}")
async def compare_prices(
    chain_name: str,
    sell_token: str,
    buy_token: str,
    sell_amount: str,
    sources: Optional[str] = Query(None, description="Comma-separated list of sources to compare")
):
    """Compare prices across different DEX sources"""
    if chain_name not in SUPPORTED_CHAINS:
        raise HTTPException(status_code=400, detail=f"Unsupported chain: {chain_name}")
    
    chain_config = SUPPORTED_CHAINS[chain_name]
    
    # Get aggregated price
    params = {
        "chainId": chain_config.chain_id,
        "sellToken": sell_token,
        "buyToken": buy_token,
        "sellAmount": sell_amount
    }
    
    try:
        aggregated = await zero_x_client._make_request(
            "GET",
            "/swap/allowance-holder/price",
            chain_config.chain_id,
            params=params
        )
        
        result = {
            "aggregated": {
                "buy_amount": aggregated.get("buyAmount"),
                "sell_amount": aggregated.get("sellAmount"),
                "sources": aggregated.get("sources", []),
                "estimated_gas": aggregated.get("estimatedGas"),
                "gas_price": aggregated.get("gasPrice")
            }
        }
        
        # If specific sources requested, get individual quotes
        if sources:
            source_list = sources.split(",")
            result["individual_sources"] = {}
            
            for source in source_list:
                try:
                    source_params = params.copy()
                    source_params["includedSources"] = source.strip()
                    
                    source_response = await zero_x_client._make_request(
                        "GET",
                        "/swap/allowance-holder/price",
                        chain_config.chain_id,
                        params=source_params
                    )
                    
                    result["individual_sources"][source] = {
                        "buy_amount": source_response.get("buyAmount"),
                        "sell_amount": source_response.get("sellAmount")
                    }
                except Exception as e:
                    result["individual_sources"][source] = {"error": str(e)}
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to compare prices: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)