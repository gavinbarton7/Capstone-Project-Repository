import { useCallback, useEffect, useState } from 'react'
import { usePlaidLink } from 'react-plaid-link'
import {
    createPlaidLinkToken,
    disconnectPlaid,
    exchangePlaidToken,
    getAccounts,
    syncPlaidTransactions
} from '../api'

function BankAccounts() {
    const [linkToken, setLinkToken] = useState(null)
    // Saved in the backend (GET /api/accounts), not in localStorage.
    // Checking, savings AND credit cards are shown.
    const [accounts, setAccounts] = useState([])
    const [errorMessage, setErrorMessage] = useState('')
    const [noticeMessage, setNoticeMessage] = useState('')
    const [isConnecting, setIsConnecting] = useState(false)
    const [isRefreshing, setIsRefreshing] = useState(false)
    const [plaidAvailable, setPlaidAvailable] = useState(true)
    // Any account linked through Plaid
    const [hasLinkedBank, setHasLinkedBank] = useState(false)
    const [confirmDisconnect, setConfirmDisconnect] = useState(false)
    const [isDisconnecting, setIsDisconnecting] = useState(false)

    const loadAccounts = useCallback(async () => {
        const data = await getAccounts()
        setAccounts(data.accounts || [])
        setPlaidAvailable(Boolean(data.plaid_available))
        setHasLinkedBank(
            (data.accounts || []).some(account => account.source === 'plaid')
        )
        return data
    }, [])

    useEffect(() => {
        async function start() {
            let data
            try {
                data = await loadAccounts()
            } catch (error) {
                setErrorMessage(error.message)
                return
            }

            if (!data.plaid_available) {
                // The backend has no Plaid keys / packages: do not ask for a token
                return
            }

            try {
                const { link_token: token } = await createPlaidLinkToken()
                setLinkToken(token)
            } catch (error) {
                console.error('Unable to create Plaid link token:', error)
                setErrorMessage('Unable to connect to Plaid.')
            }
        }

        start()
    }, [loadAccounts])

    const { open, ready } = usePlaidLink({
        token: linkToken,

        onSuccess: async (publicToken, metadata) => {
            try {
                setIsConnecting(true)
                setErrorMessage('')
                setNoticeMessage('')

                // The backend saves the bank + its accounts, pulls the
                // transactions into Expenses and the holdings into Investments
                const data = await exchangePlaidToken({
                    publicToken,
                    institutionName: metadata?.institution?.name
                })

                await loadAccounts()

                // Every account is saved (there is no account limit any more)
                setNoticeMessage(data.sync_error || '')
            } catch (error) {
                console.error('Unable to retrieve Plaid accounts:', error)
                setErrorMessage(error.message || 'Unable to load bank accounts.')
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

    async function refreshFromBank() {
        setIsRefreshing(true)
        setErrorMessage('')
        setNoticeMessage('')
        try {
            const result = await syncPlaidTransactions()
            await loadAccounts()
            setNoticeMessage(
                `Updated from your bank: ${result.added || 0} new transaction(s).`
            )
        } catch (error) {
            setErrorMessage(error.message)
        } finally {
            setIsRefreshing(false)
        }
    }

    async function handleDisconnect() {
        setIsDisconnecting(true)
        setErrorMessage('')
        setNoticeMessage('')
        try {
            const result = await disconnectPlaid()
            await loadAccounts()
            setNoticeMessage(
                `Plaid disconnected: removed ${result.removed_accounts} account(s) and ${result.removed_expenses} imported expense(s). Your own expenses were kept.`
            )
            // A fresh token so Connect to Plaid works again straight away
            const { link_token: token } = await createPlaidLinkToken()
            setLinkToken(token)
        } catch (error) {
            setErrorMessage(error.message || 'Unable to disconnect Plaid.')
        } finally {
            setIsDisconnecting(false)
            setConfirmDisconnect(false)
        }
    }

    // A credit card's balance is money owed, so it is not added to the bank total
    const isCreditCard = account => account.kind === 'credit_card'

    const totalBalance = accounts
        .filter(account => !isCreditCard(account))
        .reduce(
            (total, account) =>
                total + Number(account.current_balance || 0),
            0
        )

    const creditCards = accounts.filter(isCreditCard)

    const totalOwed = creditCards.reduce(
        (total, account) =>
            total + Number(account.current_balance || 0),
        0
    )

    function formatMoney(amount) {
        return amount.toLocaleString('en-US', {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        })
    }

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
                    {hasLinkedBank && (
                        <button
                            type="button"
                            className="btn month-button"
                            onClick={refreshFromBank}
                            disabled={isRefreshing}
                        >
                            {isRefreshing ? 'Refreshing...' : 'Refresh from bank'}
                        </button>
                    )}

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

                    {/* Moved here from Settings: right beside Connect to Plaid.
                        Two steps (Disconnect, then Confirm) so it is not clicked by accident. */}
                    {hasLinkedBank && !confirmDisconnect && (
                        <button
                            type="button"
                            className="btn month-button disconnect-plaid-button"
                            onClick={() => setConfirmDisconnect(true)}
                            disabled={isDisconnecting}
                        >
                            Disconnect Plaid
                        </button>
                    )}

                    {hasLinkedBank && confirmDisconnect && (
                        <>
                            <button
                                type="button"
                                className="btn month-button disconnect-plaid-button"
                                onClick={handleDisconnect}
                                disabled={isDisconnecting}
                            >
                                {isDisconnecting ? 'Disconnecting...' : 'Confirm disconnect'}
                            </button>
                            <button
                                type="button"
                                className="btn month-button"
                                onClick={() => setConfirmDisconnect(false)}
                                disabled={isDisconnecting}
                            >
                                Cancel
                            </button>
                        </>
                    )}
                </div>
            </div>

            {errorMessage && (
                <div className="bank-error-message">
                    {errorMessage}
                </div>
            )}

            {!plaidAvailable && !errorMessage && (
                <div className="bank-error-message">
                    Plaid is not set up on the backend. Add PLAID_CLIENT_ID and
                    PLAID_SECRET to Back_end/.env and restart the backend.
                </div>
            )}

            {confirmDisconnect && (
                <div className="bank-error-message">
                    Disconnecting removes the accounts linked through Plaid, the
                    expenses imported from them and your Plaid investments.
                    Expenses you added yourself are kept.
                </div>
            )}

            {noticeMessage && (
                <div className="bank-error-message">
                    {noticeMessage}
                </div>
            )}

            {accounts.length > 0 && (
                <>
                    <div className="bank-summary-card">
                        <div>
                            <span>Total bank balance</span>
                            <h2>
                                ${formatMoney(totalBalance)}
                            </h2>
                            {creditCards.length > 0 && (
                                <span className="bank-summary-owed">
                                    Credit card balance owed: ${formatMoney(totalOwed)}
                                </span>
                            )}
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
                                key={account.id}
                            >
                                <div className="bank-card-top">
                                    <div>
                                        <span className="bank-card-label">
                                            {account.institution_name || 'Bank account'}
                                        </span>

                                        <h3>{account.name}</h3>
                                    </div>

                                    <span className="bank-account-badge">
                                        {account.subtype}
                                    </span>
                                </div>

                                {account.mask && (
                                    <div className="bank-account-number">
                                        •••• {account.mask}
                                    </div>
                                )}

                                <div className="bank-balance-section">
                                    <span>
                                        {isCreditCard(account)
                                            ? 'Amount owed'
                                            : 'Current balance'}
                                    </span>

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

                    <h3>No accounts connected</h3>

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