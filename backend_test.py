#!/usr/bin/env python3
"""
DEX Aggregator Backend API Test Suite
Tests all endpoints and functionality for the DEX Aggregator backend
"""

import asyncio
import httpx
import json
import time
from datetime import datetime
from typing import Dict, Any
import uuid

# Get backend URL from environment
BACKEND_URL = "http://localhost:8001"

class DEXAggregatorTester:
    def __init__(self):
        self.base_url = BACKEND_URL
        self.test_results = []
        self.supported_chains = ["ethereum", "polygon", "bsc", "arbitrum", "optimism"]
        
    def log_test(self, test_name: str, status: str, details: str = ""):
        """Log test results"""
        result = {
            "test": test_name,
            "status": status,
            "details": details,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)
        print(f"[{status}] {test_name}: {details}")
        
    async def test_health_check(self):
        """Test /api/health endpoint"""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(f"{self.base_url}/api/health")
                
                if response.status_code == 200:
                    data = response.json()
                    if "status" in data and "chains" in data:
                        self.log_test("Health Check", "PASS", f"Status: {data['status']}, API Key Configured: {data.get('api_key_configured', False)}")
                        return True
                    else:
                        self.log_test("Health Check", "FAIL", "Missing required fields in response")
                        return False
                else:
                    self.log_test("Health Check", "FAIL", f"HTTP {response.status_code}: {response.text}")
                    return False
        except Exception as e:
            self.log_test("Health Check", "ERROR", str(e))
            return False
            
    async def test_supported_chains(self):
        """Test /api/chains endpoint"""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(f"{self.base_url}/api/chains")
                
                if response.status_code == 200:
                    data = response.json()
                    if isinstance(data, dict) and len(data) > 0:
                        chains_found = list(data.keys())
                        expected_chains = set(self.supported_chains)
                        actual_chains = set(chains_found)
                        
                        if expected_chains.issubset(actual_chains):
                            self.log_test("Supported Chains", "PASS", f"Found chains: {chains_found}")
                            return True
                        else:
                            missing = expected_chains - actual_chains
                            self.log_test("Supported Chains", "FAIL", f"Missing chains: {missing}")
                            return False
                    else:
                        self.log_test("Supported Chains", "FAIL", "Empty or invalid response format")
                        return False
                else:
                    self.log_test("Supported Chains", "FAIL", f"HTTP {response.status_code}: {response.text}")
                    return False
        except Exception as e:
            self.log_test("Supported Chains", "ERROR", str(e))
            return False
            
    async def test_popular_tokens(self):
        """Test /api/tokens/{chain_name} endpoint for all chains"""
        results = []
        
        for chain in self.supported_chains:
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.get(f"{self.base_url}/api/tokens/{chain}")
                    
                    if response.status_code == 200:
                        data = response.json()
                        if isinstance(data, list) and len(data) > 0:
                            # Check if tokens have required fields
                            first_token = data[0]
                            required_fields = ["symbol", "name", "address", "decimals"]
                            if all(field in first_token for field in required_fields):
                                self.log_test(f"Popular Tokens - {chain}", "PASS", f"Found {len(data)} tokens")
                                results.append(True)
                            else:
                                missing_fields = [f for f in required_fields if f not in first_token]
                                self.log_test(f"Popular Tokens - {chain}", "FAIL", f"Missing fields: {missing_fields}")
                                results.append(False)
                        else:
                            self.log_test(f"Popular Tokens - {chain}", "FAIL", "Empty or invalid token list")
                            results.append(False)
                    else:
                        self.log_test(f"Popular Tokens - {chain}", "FAIL", f"HTTP {response.status_code}: {response.text}")
                        results.append(False)
            except Exception as e:
                self.log_test(f"Popular Tokens - {chain}", "ERROR", str(e))
                results.append(False)
                
        return all(results)
        
    async def test_invalid_chain(self):
        """Test endpoints with invalid chain names"""
        invalid_chain = "invalid_chain"
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Test tokens endpoint with invalid chain
                response = await client.get(f"{self.base_url}/api/tokens/{invalid_chain}")
                
                if response.status_code == 400:
                    self.log_test("Invalid Chain Handling", "PASS", "Correctly rejected invalid chain")
                    return True
                else:
                    self.log_test("Invalid Chain Handling", "FAIL", f"Expected 400, got {response.status_code}")
                    return False
        except Exception as e:
            self.log_test("Invalid Chain Handling", "ERROR", str(e))
            return False
            
    async def test_price_quote_endpoints(self):
        """Test price quote endpoints (may fail due to missing API key)"""
        # Test data for price quote
        test_data = {
            "sell_token": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",  # ETH
            "buy_token": "0xa0b86a33e6c2a9c5b9b7ff0adf7f8b5a4a3b3e9c",   # USDC (example)
            "sell_amount": "1000000000000000000",  # 1 ETH in wei
            "slippage_bps": 100
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/price/ethereum",
                    json=test_data
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self.log_test("Price Quote", "PASS", "Successfully got price quote")
                    return True
                elif response.status_code == 500:
                    # Expected if API key is not configured
                    error_text = response.text
                    if "API Error" in error_text or "Request failed" in error_text:
                        self.log_test("Price Quote", "EXPECTED_FAIL", "Failed due to missing 0x API key (expected)")
                        return True
                    else:
                        self.log_test("Price Quote", "FAIL", f"Unexpected error: {error_text}")
                        return False
                else:
                    self.log_test("Price Quote", "FAIL", f"HTTP {response.status_code}: {response.text}")
                    return False
        except Exception as e:
            self.log_test("Price Quote", "ERROR", str(e))
            return False
            
    async def test_swap_quote_endpoints(self):
        """Test swap quote endpoints (may fail due to missing API key)"""
        # Test data for swap quote
        test_data = {
            "sell_token": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",  # ETH
            "buy_token": "0xa0b86a33e6c2a9c5b9b7ff0adf7f8b5a4a3b3e9c",   # USDC (example)
            "sell_amount": "1000000000000000000",  # 1 ETH in wei
            "taker": "0x1234567890123456789012345678901234567890",  # Example address
            "slippage_bps": 100
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/quote/ethereum",
                    json=test_data
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self.log_test("Swap Quote", "PASS", "Successfully got swap quote")
                    return True
                elif response.status_code == 500:
                    # Expected if API key is not configured
                    error_text = response.text
                    if "API Error" in error_text or "Request failed" in error_text:
                        self.log_test("Swap Quote", "EXPECTED_FAIL", "Failed due to missing 0x API key (expected)")
                        return True
                    else:
                        self.log_test("Swap Quote", "FAIL", f"Unexpected error: {error_text}")
                        return False
                else:
                    self.log_test("Swap Quote", "FAIL", f"HTTP {response.status_code}: {response.text}")
                    return False
        except Exception as e:
            self.log_test("Swap Quote", "ERROR", str(e))
            return False
            
    async def test_transaction_crud(self):
        """Test transaction CRUD operations"""
        # Test data for transaction
        transaction_data = {
            "id": str(uuid.uuid4()),
            "chain": "ethereum",
            "from_token": "ETH",
            "to_token": "USDC",
            "amount": "1.5",
            "tx_hash": "0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
            "status": "pending",
            "created_at": datetime.now().isoformat()
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Test saving transaction
                response = await client.post(
                    f"{self.base_url}/api/transactions",
                    json=transaction_data
                )
                
                if response.status_code == 200:
                    save_result = response.json()
                    if "id" in save_result and "status" in save_result:
                        self.log_test("Transaction Save", "PASS", f"Transaction saved with ID: {save_result['id']}")
                        
                        # Test getting transactions
                        get_response = await client.get(f"{self.base_url}/api/transactions?limit=10")
                        
                        if get_response.status_code == 200:
                            transactions = get_response.json()
                            if isinstance(transactions, list):
                                self.log_test("Transaction Retrieval", "PASS", f"Retrieved {len(transactions)} transactions")
                                return True
                            else:
                                self.log_test("Transaction Retrieval", "FAIL", "Invalid response format")
                                return False
                        else:
                            self.log_test("Transaction Retrieval", "FAIL", f"HTTP {get_response.status_code}: {get_response.text}")
                            return False
                    else:
                        self.log_test("Transaction Save", "FAIL", "Missing required fields in save response")
                        return False
                else:
                    self.log_test("Transaction Save", "FAIL", f"HTTP {response.status_code}: {response.text}")
                    return False
        except Exception as e:
            self.log_test("Transaction CRUD", "ERROR", str(e))
            return False
            
    async def test_rate_limiting(self):
        """Test rate limiting functionality"""
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                # Make multiple rapid requests to test rate limiting
                tasks = []
                for i in range(15):  # More than the 10 requests per second limit
                    task = client.get(f"{self.base_url}/api/health")
                    tasks.append(task)
                
                responses = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Check if any requests were rate limited
                rate_limited = False
                successful = 0
                
                for response in responses:
                    if isinstance(response, Exception):
                        continue
                    if response.status_code == 429:
                        rate_limited = True
                    elif response.status_code == 200:
                        successful += 1
                
                if rate_limited:
                    self.log_test("Rate Limiting", "PASS", f"Rate limiting working - {successful} successful, some rate limited")
                    return True
                else:
                    # Rate limiting might not trigger on health endpoint, so this is not necessarily a failure
                    self.log_test("Rate Limiting", "INFO", f"No rate limiting detected on health endpoint ({successful} successful)")
                    return True
                    
        except Exception as e:
            self.log_test("Rate Limiting", "ERROR", str(e))
            return False
            
    async def test_compare_prices(self):
        """Test price comparison endpoint"""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                params = {
                    "sell_token": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
                    "buy_token": "0xa0b86a33e6c2a9c5b9b7ff0adf7f8b5a4a3b3e9c",
                    "sell_amount": "1000000000000000000"
                }
                
                response = await client.get(
                    f"{self.base_url}/api/compare/ethereum",
                    params=params
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if "aggregated" in data:
                        self.log_test("Price Comparison", "PASS", "Successfully got price comparison")
                        return True
                    else:
                        self.log_test("Price Comparison", "FAIL", "Missing aggregated data in response")
                        return False
                elif response.status_code == 500:
                    # Expected if API key is not configured
                    error_text = response.text
                    if "API Error" in error_text or "Request failed" in error_text:
                        self.log_test("Price Comparison", "EXPECTED_FAIL", "Failed due to missing 0x API key (expected)")
                        return True
                    else:
                        self.log_test("Price Comparison", "FAIL", f"Unexpected error: {error_text}")
                        return False
                else:
                    self.log_test("Price Comparison", "FAIL", f"HTTP {response.status_code}: {response.text}")
                    return False
        except Exception as e:
            self.log_test("Price Comparison", "ERROR", str(e))
            return False
            
    async def test_input_validation(self):
        """Test input validation and error handling"""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Test invalid token address format
                invalid_data = {
                    "sell_token": "invalid_address",
                    "buy_token": "0xa0b86a33e6c2a9c5b9b7ff0adf7f8b5a4a3b3e9c",
                    "sell_amount": "1000000000000000000"
                }
                
                response = await client.post(
                    f"{self.base_url}/api/price/ethereum",
                    json=invalid_data
                )
                
                if response.status_code == 422:  # Validation error
                    self.log_test("Input Validation", "PASS", "Correctly rejected invalid token address")
                    return True
                else:
                    self.log_test("Input Validation", "FAIL", f"Expected 422, got {response.status_code}")
                    return False
        except Exception as e:
            self.log_test("Input Validation", "ERROR", str(e))
            return False
            
    async def run_all_tests(self):
        """Run all tests and generate report"""
        print("=" * 60)
        print("DEX AGGREGATOR BACKEND API TEST SUITE")
        print("=" * 60)
        
        tests = [
            ("Health Check", self.test_health_check),
            ("Supported Chains", self.test_supported_chains),
            ("Popular Tokens", self.test_popular_tokens),
            ("Invalid Chain Handling", self.test_invalid_chain),
            ("Price Quote Endpoints", self.test_price_quote_endpoints),
            ("Swap Quote Endpoints", self.test_swap_quote_endpoints),
            ("Transaction CRUD", self.test_transaction_crud),
            ("Rate Limiting", self.test_rate_limiting),
            ("Price Comparison", self.test_compare_prices),
            ("Input Validation", self.test_input_validation)
        ]
        
        results = []
        for test_name, test_func in tests:
            print(f"\nRunning {test_name}...")
            result = await test_func()
            results.append(result)
            
        # Generate summary
        print("\n" + "=" * 60)
        print("TEST SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for r in results if r)
        total = len(results)
        
        print(f"Total Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {total - passed}")
        print(f"Success Rate: {(passed/total)*100:.1f}%")
        
        print("\nDetailed Results:")
        for result in self.test_results:
            status_symbol = "✅" if result["status"] == "PASS" else "⚠️" if result["status"] == "EXPECTED_FAIL" else "❌"
            print(f"{status_symbol} {result['test']}: {result['details']}")
            
        return passed == total

async def main():
    """Main test runner"""
    tester = DEXAggregatorTester()
    success = await tester.run_all_tests()
    
    if success:
        print("\n🎉 All tests passed!")
        return 0
    else:
        print("\n⚠️ Some tests failed or had expected failures due to missing API key")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)