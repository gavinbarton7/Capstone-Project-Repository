import { useEffect, useState } from 'react'
import { usePlaidLink } from 'react-plaid-link'
import { loadAccounts } from '../backend'
function BankAccounts() {
    const [linkToken, setLinkToken] = useState(null)
    // The accounts are saved by the backend, so they are still here after signing in again
    const [accounts, setAccounts] = useState([])
    const [errorMessage, setErrorMessage] = useState('')
    const [isConnecting, setIsConnecting] = useState(false)

    const bankAccountTypes = [
        'checking',
        'savings',
        'cd',
        'money market',
        'cash management'
    ]

    function bankOnly(saved) {
        return saved.filter(account =>
            bankAccountTypes.includes(
                String(account.subtype).toLowerCase()
            )
        )
    }

    async function refreshAccounts() {
        try {
            setAccounts(bankOnly(await loadAccounts()))
        } catch (error) {
            console.error('Unable to load bank accounts:', error)
        }
    }

    useEffect(() => {
        loadAccounts()
            .then(saved => setAccounts(bankOnly(saved)))
            .catch(error => {
                console.error('Unable to load bank accounts:', error)
            })
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])
    useEffect(() => {
        async function createLinkToken() {
            try {
                const response = await fetch('/api/plaid/link-token', {
                    method: 'POST',
                    credentials: 'include'
                })

                const data = await response.json()

                if (!response.ok) {
                    setErrorMessage('Unable to connect to Plaid.')
                    return
                }

                setLinkToken(data.link_token)
            } catch (error) {
                console.error('Unable to create Plaid link token:', error)
                setErrorMessage('Unable to connect to Plaid.')
            }
        }

        createLinkToken()
    }, [])

    const { open, ready } = usePlaidLink({
        token: linkToken,

        onSuccess: async (publicToken) => {
            try {
                setIsConnecting(true)
                setErrorMessage('')

                const response = await fetch('/api/plaid/exchange-token', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    credentials: 'include',
                    body: JSON.stringify({
                        public_token: publicToken
                    })
                })

                if (!response.ok) {
                    setErrorMessage('Unable to load bank accounts.')
                    return
                }

                // The backend saved the accounts; show the saved list
                await refreshAccounts()
            } catch (error) {
                console.error('Unable to retrieve Plaid accounts:', error)
                setErrorMessage('Unable to load bank accounts.')
            } finally {
                setIsConnecting(false)
            }
        },

        onExit: (error) => {
            if (error) {
                console.error('Plaid Link error:', error)
            }
        }
    })

    const totalBalance = accounts.reduce(
        (total, account) =>
            total + Number(account.current_balance || 0),
        0
    )

    return (
        <div className="dashboard-content bank-accounts-page">

            <div className="dashboard-heading">
                <div>
                    <h1>Bank Accounts</h1>
                    <p>
                        View balances and manage your connected accounts.
                    </p>
                </div>

                <div className="dashboard-actions">
                    <button
                        type="button"
                        className="btn new-budget-button"
                        onClick={() => open()}
                        disabled={!ready || !linkToken || isConnecting}
                    >
                        {isConnecting
                            ? 'Connecting...'
                            : 'Connect to Plaid'}
                    </button>
                </div>
            </div>

            {errorMessage && (
                <div className="bank-error-message">
                    {errorMessage}
                </div>
            )}

            {accounts.length > 0 && (
                <>
                    <div className="bank-summary-card">
                        <div>
                            <span>Total bank balance</span>
                            <h2>
                                ${totalBalance.toLocaleString('en-US', {
                                minimumFractionDigits: 2,
                                maximumFractionDigits: 2
                            })}
                            </h2>
                        </div>

                        <div className="bank-summary-count">
                            <strong>{accounts.length}</strong>
                            <span>
                                {accounts.length === 1
                                    ? 'Connected account'
                                    : 'Connected accounts'}
                            </span>
                        </div>
                    </div>

                    <div className="bank-account-grid">
                        {accounts.map(account => (
                            <div
                                className="bank-account-card"
                                key={account.account_id}
                            >
                                <div className="bank-card-top">
                                    <div>
                                        <span className="bank-card-label">
                                            Bank account
                                        </span>

                                        <h3>{account.name}</h3>
                                    </div>

                                    <span className="bank-account-badge">
                                        {account.subtype}
                                    </span>
                                </div>

                                <div className="bank-account-number">
                                    •••• {account.mask}
                                </div>

                                <div className="bank-balance-section">
                                    <span>Current balance</span>

                                    <strong>
                                        $
                                        {Number(
                                            account.current_balance || 0
                                        ).toLocaleString('en-US', {
                                            minimumFractionDigits: 2,
                                            maximumFractionDigits: 2
                                        })}
                                    </strong>
                                </div>
                            </div>
                        ))}
                    </div>
                </>
            )}

            {accounts.length === 0 && !errorMessage && (
                <div className="bank-empty-state">
                    <div className="bank-empty-icon">$</div>

                    <h3>No bank accounts connected</h3>

                    <p>
                        Connect a Plaid Sandbox account to view your
                        balances here.
                    </p>
                </div>
            )}

        </div>
    )
}

export default BankAccounts