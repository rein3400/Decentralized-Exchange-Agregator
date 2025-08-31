import React, { useState, useEffect, useCallback } from 'react';
import './App.css';

const SUPPORTED_CHAINS = {
  ethereum: { name: 'Ethereum', symbol: 'ETH', chainId: '1' },
  polygon: { name: 'Polygon', symbol: 'MATIC', chainId: '137' },
  bsc: { name: 'BSC', symbol: 'BNB', chainId: '56' },
  arbitrum: { name: 'Arbitrum', symbol: 'ETH', chainId: '42161' },
  optimism: { name: 'Optimism', symbol: 'ETH', chainId: '10' }
};

const API_BASE_URL = process.env.REACT_APP_BACKEND_URL || 'http://localhost:8001';

function App() {
  const [selectedChain, setSelectedChain] = useState('ethereum');
  const [tokens, setTokens] = useState([]);
  const [fromToken, setFromToken] = useState('');
  const [toToken, setToToken] = useState('');
  const [fromAmount, setFromAmount] = useState('');
  const [toAmount, setToAmount] = useState('');
  const [priceQuote, setPriceQuote] = useState(null);
  const [loading, setLoading] = useState(false);
  const [walletAddress, setWalletAddress] = useState('');
  const [connected, setConnected] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [transactions, setTransactions] = useState([]);
  const [swapQuote, setSwapQuote] = useState(null);
  const [priceComparison, setPriceComparison] = useState(null);
  const [slippage, setSlippage] = useState(1.0);

  // Load tokens when chain changes
  useEffect(() => {
    loadTokens();
  }, [selectedChain]);

  // Auto-get price quote when inputs change
  useEffect(() => {
    if (fromToken && toToken && fromAmount && fromToken !== toToken) {
      const timeoutId = setTimeout(() => {
        getPriceQuote();
      }, 500);
      return () => clearTimeout(timeoutId);
    }
  }, [fromToken, toToken, fromAmount, selectedChain]);

  const loadTokens = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/tokens/${selectedChain}`);
      const data = await response.json();
      setTokens(data);
      
      // Set default tokens
      if (data.length > 0) {
        setFromToken(data[0].address);
        if (data.length > 1) {
          setToToken(data[1].address);
        }
      }
    } catch (error) {
      console.error('Failed to load tokens:', error);
    }
  };

  const getPriceQuote = async () => {
    if (!fromToken || !toToken || !fromAmount) return;
    
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/price/${selectedChain}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sell_token: fromToken,
          buy_token: toToken,
          sell_amount: parseFloat(fromAmount) * Math.pow(10, 18), // Convert to wei
          slippage_bps: slippage * 100
        })
      });
      
      if (response.ok) {
        const data = await response.json();
        setPriceQuote(data);
        
        // Convert buy amount back to readable format
        const buyAmount = parseFloat(data.buyAmount) / Math.pow(10, 18);
        setToAmount(buyAmount.toFixed(6));
        
        // Get price comparison
        await getPriceComparison();
      } else {
        const errorData = await response.json().catch(() => ({}));
        console.error('Failed to get price quote:', response.status, errorData);
        setPriceQuote(null);
        alert(`Failed to get price quote: ${errorData.detail || 'Unknown error'}`);
      }
    } catch (error) {
      console.error('Error getting price quote:', error);
      setPriceQuote(null);
    } finally {
      setLoading(false);
    }
  };

  const getPriceComparison = async () => {
    if (!fromToken || !toToken || !fromAmount) return;
    
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/compare/${selectedChain}?sell_token=${fromToken}&buy_token=${toToken}&sell_amount=${parseFloat(fromAmount) * Math.pow(10, 18)}&sources=Uniswap_V3,SushiSwap,Curve`
      );
      
      if (response.ok) {
        const data = await response.json();
        setPriceComparison(data);
      }
    } catch (error) {
      console.error('Error getting price comparison:', error);
    }
  };

  const getSwapQuote = async () => {
    if (!connected || !walletAddress) {
      alert('Please connect your wallet first');
      return;
    }
    
    if (!fromToken || !toToken || !fromAmount) {
      alert('Please select tokens and amount');
      return;
    }
    
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/quote/${selectedChain}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sell_token: fromToken,
          buy_token: toToken,
          sell_amount: (parseFloat(fromAmount) * Math.pow(10, 18)).toString(),
          taker: walletAddress,
          slippage_bps: slippage * 100
        })
      });
      
      if (response.ok) {
        const data = await response.json();
        setSwapQuote(data);
      } else {
        const error = await response.json().catch(() => ({}));
        console.error('Failed to get swap quote:', response.status, error);
        alert(`Failed to get swap quote: ${error.detail || 'Unknown error'}`);
      }
    } catch (error) {
      console.error('Error getting swap quote:', error);
      alert('Error getting swap quote');
    } finally {
      setLoading(false);
    }
  };

  const connectWallet = async () => {
    if (connecting || connected) return;
    
    if (typeof window.ethereum !== 'undefined') {
      setConnecting(true);
      try {
        const accounts = await window.ethereum.request({
          method: 'eth_requestAccounts'
        });
        setWalletAddress(accounts[0]);
        setConnected(true);
        
        // Save wallet connection to backend
        try {
          await fetch(`${API_BASE_URL}/api/wallet/connect`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              wallet_address: accounts[0],
              chain: selectedChain
            })
          });
        } catch (dbError) {
          console.warn('Failed to save wallet connection to database:', dbError);
        }
        
        // Switch to correct network
        const chainId = SUPPORTED_CHAINS[selectedChain].chainId;
        try {
          await window.ethereum.request({
            method: 'wallet_switchEthereumChain',
            params: [{ chainId: `0x${parseInt(chainId).toString(16)}` }]
          });
        } catch (switchError) {
          // This error code indicates that the chain has not been added to MetaMask
          if (switchError.code === 4902) {
            console.warn('Chain not added to MetaMask:', switchError);
            // You could prompt user to add the chain here
          }
          console.warn('Failed to switch network:', switchError);
        }
      } catch (error) {
        console.error('Failed to connect wallet:', error);
        if (error.code === -32002) {
          alert('Wallet connection already in progress. Please check your MetaMask extension.');
        } else {
          alert(`Failed to connect wallet: ${error.message}`);
        }
      } finally {
        setConnecting(false);
      }
    } else {
      alert('Please install MetaMask to use this application');
    }
  };

  const disconnectWallet = async () => {
    try {
      // Disconnect wallet from backend
      await fetch(`${API_BASE_URL}/api/wallet/disconnect`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ wallet_address: walletAddress })
      });
    } catch (error) {
      console.warn('Failed to disconnect wallet from database:', error);
    }
    
    setWalletAddress('');
    setConnected(false);
    setConnecting(false);
    alert('Wallet disconnected successfully');
  };

  const executeSwap = async () => {
    if (!swapQuote || !window.ethereum) return;
    
    try {
      const txHash = await window.ethereum.request({
        method: 'eth_sendTransaction',
        params: [swapQuote.transaction]
      });
      
      // Save transaction to database
      await fetch(`${API_BASE_URL}/api/transactions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: Date.now().toString(),
          chain: selectedChain,
          from_token: fromToken,
          to_token: toToken,
          amount: fromAmount,
          tx_hash: txHash,
          status: 'pending'
        })
      });
      
      alert(`Swap transaction submitted: ${txHash}`);
      setSwapQuote(null);
      loadTransactions();
    } catch (error) {
      console.error('Swap failed:', error);
      alert('Swap transaction failed');
    }
  };

  const loadTransactions = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/transactions`);
      if (response.ok) {
        const data = await response.json();
        setTransactions(data.slice(0, 10)); // Show last 10 transactions
      }
    } catch (error) {
      console.error('Failed to load transactions:', error);
    }
  };

  const swapTokens = () => {
    const temp = fromToken;
    setFromToken(toToken);
    setToToken(temp);
    
    const tempAmount = fromAmount;
    setFromAmount(toAmount);
    setToAmount(tempAmount);
  };

  const getTokenSymbol = (address) => {
    const token = tokens.find(t => t.address.toLowerCase() === address.toLowerCase());
    return token ? token.symbol : 'Unknown';
  };

  const formatAmount = (amount, decimals = 6) => {
    return parseFloat(amount).toFixed(decimals);
  };

  return (
    <div className="App">
      <header className="app-header">
        <h1>🔄 DEX Aggregator</h1>
        <p>Cross-Chain Swap with Best Prices</p>
      </header>

      <main className="main-content">
        {/* Chain Selection */}
        <div className="chain-selector">
          <h3>Select Network</h3>
          <div className="chain-buttons">
            {Object.entries(SUPPORTED_CHAINS).map(([key, chain]) => (
              <button
                key={key}
                className={`chain-btn ${selectedChain === key ? 'active' : ''}`}
                onClick={() => setSelectedChain(key)}
              >
                {chain.name}
              </button>
            ))}
          </div>
        </div>

        {/* Wallet Connection */}
        <div className="wallet-section">
          {!connected ? (
            <button
              className="connect-wallet-btn"
              onClick={connectWallet}
              disabled={connecting}
            >
              {connecting ? 'Connecting...' : 'Connect Wallet'}
            </button>
          ) : (
            <div className="wallet-info">
              <span className="wallet-status">🟢 Connected</span>
              <span className="wallet-address">
                {walletAddress.slice(0, 6)}...{walletAddress.slice(-4)}
              </span>
              <button
                className="disconnect-wallet-btn"
                onClick={disconnectWallet}
              >
                Logout
              </button>
            </div>
          )}
        </div>

        {/* Swap Interface */}
        <div className="swap-container">
          <div className="swap-header">
            <h2>Swap Tokens</h2>
            <div className="slippage-settings">
              <label>Slippage: </label>
              <select 
                value={slippage} 
                onChange={(e) => setSlippage(parseFloat(e.target.value))}
              >
                <option value={0.5}>0.5%</option>
                <option value={1.0}>1.0%</option>
                <option value={2.0}>2.0%</option>
                <option value={5.0}>5.0%</option>
              </select>
            </div>
          </div>

          {/* From Token */}
          <div className="token-input">
            <div className="token-input-header">
              <span>From</span>
              <span className="balance">Balance: 0.00</span>
            </div>
            <div className="token-input-body">
              <input
                type="number"
                placeholder="0.0"
                value={fromAmount}
                onChange={(e) => setFromAmount(e.target.value)}
                className="amount-input"
              />
              <select
                value={fromToken}
                onChange={(e) => setFromToken(e.target.value)}
                className="token-select"
              >
                <option value="">Select Token</option>
                {tokens.map(token => (
                  <option key={token.address} value={token.address}>
                    {token.symbol} - {token.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Swap Button */}
          <div className="swap-arrow-container">
            <button className="swap-arrow-btn" onClick={swapTokens}>
              ⇅
            </button>
          </div>

          {/* To Token */}
          <div className="token-input">
            <div className="token-input-header">
              <span>To</span>
              <span className="estimated">Estimated</span>
            </div>
            <div className="token-input-body">
              <input
                type="number"
                placeholder="0.0"
                value={toAmount}
                readOnly
                className="amount-input"
              />
              <select
                value={toToken}
                onChange={(e) => setToToken(e.target.value)}
                className="token-select"
              >
                <option value="">Select Token</option>
                {tokens.map(token => (
                  <option key={token.address} value={token.address}>
                    {token.symbol} - {token.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Price Info */}
          {priceQuote && (
            <div className="price-info">
              <div className="price-details">
                <div className="price-row">
                  <span>Rate:</span>
                  <span>1 {getTokenSymbol(fromToken)} = {formatAmount(parseFloat(priceQuote.buyAmount) / parseFloat(priceQuote.sellAmount))} {getTokenSymbol(toToken)}</span>
                </div>
                <div className="price-row">
                  <span>Price Impact:</span>
                  <span className={parseFloat(priceQuote.estimatedPriceImpact || 0) > 0.05 ? 'high-impact' : 'low-impact'}>
                    {priceQuote.estimatedPriceImpact ? `${(parseFloat(priceQuote.estimatedPriceImpact) * 100).toFixed(2)}%` : 'N/A'}
                  </span>
                </div>
                <div className="price-row">
                  <span>Gas Fee:</span>
                  <span>~{formatAmount(parseFloat(priceQuote.estimatedGas || 0) * parseFloat(priceQuote.gasPrice || 0) / 1e18, 6)} ETH</span>
                </div>
                <div className="price-row">
                  <span>Sources:</span>
                  <span>{priceQuote.sources?.length || 0} DEXs</span>
                </div>
              </div>
            </div>
          )}

          {/* DEX Sources */}
          {priceQuote && priceQuote.sources && (
            <div className="dex-sources">
              <h4>Liquidity Sources:</h4>
              <div className="sources-list">
                {priceQuote.sources.slice(0, 5).map((source, index) => (
                  <div key={index} className="source-item">
                    <span className="source-name">{source.name}</span>
                    <span className="source-percentage">
                      {(parseFloat(source.proportion || 0) * 100).toFixed(1)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Swap Actions */}
          <div className="swap-actions">
            {!swapQuote ? (
              <button
                className="swap-btn"
                onClick={getSwapQuote}
                disabled={loading || !fromToken || !toToken || !fromAmount || !connected}
              >
                {loading ? 'Getting Quote...' : 'Get Swap Quote'}
              </button>
            ) : (
              <div className="swap-quote-actions">
                <div className="quote-summary">
                  <p>Ready to swap {fromAmount} {getTokenSymbol(fromToken)} for ~{formatAmount(parseFloat(swapQuote.buyAmount) / 1e18)} {getTokenSymbol(toToken)}</p>
                </div>
                <div className="quote-buttons">
                  <button className="execute-swap-btn" onClick={executeSwap}>
                    Execute Swap
                  </button>
                  <button className="cancel-btn" onClick={() => setSwapQuote(null)}>
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Price Comparison */}
        {priceComparison && (
          <div className="price-comparison">
            <h3>Price Comparison</h3>
            <div className="comparison-grid">
              <div className="comparison-item">
                <h4>Best Aggregated Price</h4>
                <p>{formatAmount(parseFloat(priceComparison.aggregated.buy_amount || 0) / 1e18)} {getTokenSymbol(toToken)}</p>
              </div>
              {priceComparison.individual_sources && Object.entries(priceComparison.individual_sources).map(([source, data]) => (
                <div key={source} className="comparison-item">
                  <h4>{source}</h4>
                  <p>
                    {data.error ? 'N/A' : formatAmount(parseFloat(data.buy_amount || 0) / 1e18)} {getTokenSymbol(toToken)}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Recent Transactions */}
        <div className="transactions-section">
          <div className="transactions-header">
            <h3>Recent Transactions</h3>
            <button onClick={loadTransactions} className="refresh-btn">
              Refresh
            </button>
          </div>
          <div className="transactions-list">
            {transactions.length === 0 ? (
              <p className="no-transactions">No transactions yet</p>
            ) : (
              transactions.map(tx => (
                <div key={tx.id} className="transaction-item">
                  <div className="tx-info">
                    <span className="tx-chain">{tx.chain}</span>
                    <span className="tx-pair">
                      {getTokenSymbol(tx.from_token)} → {getTokenSymbol(tx.to_token)}
                    </span>
                    <span className="tx-amount">{tx.amount}</span>
                  </div>
                  <div className="tx-status">
                    <span className={`status ${tx.status}`}>{tx.status}</span>
                    {tx.tx_hash && (
                      <a 
                        href={`${SUPPORTED_CHAINS[tx.chain]?.explorer || '#'}/tx/${tx.tx_hash}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="tx-link"
                      >
                        View
                      </a>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </main>

      <footer className="app-footer">
        <p>DEX Aggregator - Powered by 0x Protocol</p>
        <p>Find the best prices across {Object.keys(SUPPORTED_CHAINS).length} blockchain networks</p>
      </footer>
    </div>
  );
}

export default App;