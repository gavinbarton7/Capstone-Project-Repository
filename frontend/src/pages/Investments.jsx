import { useEffect, useState } from 'react'
import { getInvestments, refreshInvestments } from '../api'

function Investments() {
    const [investments, setInvestments] = useState([])
    const [isLoading, setIsLoading] = useState(true)
    const [errorMessage, setErrorMessage] = useState('')
    const [noticeMessage, setNoticeMessage] = useState('')
    const [hasLinkedBanks, setHasLinkedBanks] = useState(false)
    const [lastUpdated, setLastUpdated] = useState('')
    const [isRefreshing, setIsRefreshing] = useState(false)

    // GET /api/plaid/investments: what Plaid reported for the linked banks
    // (saved by the backend when a bank is connected or refreshed)
    function applyInvestments(data) {
        setInvestments(data.investments || [])
        setHasLinkedBanks(Boolean(data.has_linked_banks))
        setLastUpdated(data.last_updated_display || '')
        setErrorMessage('')
    }

    function showLoadError(error) {
        console.error('Unable to load investments:', error)
        setErrorMessage(error.message || 'Unable to load investments.')
    }

    useEffect(() => {
        getInvestments()
            .then(applyInvestments)
            .catch(showLoadError)
            .finally(() => setIsLoading(false))
    }, [])

    async function handleRefresh() {
        setIsRefreshing(true)
        setNoticeMessage('')
        try {
            const result = await refreshInvestments()
            const problems = (result.errors || [])
                .map(problem => `${problem.institution || 'Bank'}: ${problem.message}`)
            setNoticeMessage(problems.join(' '))
            applyInvestments(await getInvestments())
        } catch (error) {
            setErrorMessage(error.message)
        } finally {
            setIsRefreshing(false)
        }
    }

    const totalValue = investments.reduce(
        (total, investment) =>
            total + Number(investment.value || 0),
        0
    )

    return (
        <div className="dashboard-content investments-page">

            <div className="dashboard-heading">
                <div>
                    <h1>Investments</h1>
                    <p>
                        Track your connected investment accounts and holdings.
                        {lastUpdated && ` Last updated ${lastUpdated}.`}
                    </p>
                </div>

                {hasLinkedBanks && (
                    <div className="dashboard-actions">
                        <button
                            type="button"
                            className="btn new-budget-button"
                            onClick={handleRefresh}
                            disabled={isRefreshing}
                        >
                            {isRefreshing ? 'Refreshing...' : 'Refresh from Plaid'}
                        </button>
                    </div>
                )}
            </div>

            {noticeMessage && (
                <div className="investment-error-message">
                    {noticeMessage}
                </div>
            )}

            {errorMessage && (
                <div className="investment-error-message">
                    {errorMessage}
                </div>
            )}

            {isLoading && (
                <div className="investment-empty-state">
                    <p>Loading investments...</p>
                </div>
            )}

            {!isLoading && investments.length > 0 && (
                <>
                    <div className="investment-summary-card">
                        <div>
                            <span>Total investment value</span>

                            <h2>
                                ${totalValue.toLocaleString('en-US', {
                                minimumFractionDigits: 2,
                                maximumFractionDigits: 2
                            })}
                            </h2>
                        </div>

                        <div className="investment-summary-count">
                            <strong>{investments.length}</strong>
                            <span>
                                {investments.length === 1
                                    ? 'Investment'
                                    : 'Investments'}
                            </span>
                        </div>
                    </div>

                    <div className="investment-grid">
                        {investments.map((investment, index) => (
                            <div
                                className="investment-card"
                                key={investment.id || index}
                            >
                                <div className="investment-card-top">
                                    <div>
                                        <span className="investment-card-label">
                                            Investment
                                        </span>

                                        <h3>
                                            {investment.name || 'Investment'}
                                        </h3>
                                    </div>

                                    {investment.type && (
                                        <span className="investment-badge">
                                            {investment.type}
                                        </span>
                                    )}
                                </div>

                                {investment.symbol && (
                                    <div className="investment-symbol">
                                        {investment.symbol}
                                    </div>
                                )}

                                <div className="investment-value-section">
                                    <span>Current value</span>

                                    <strong>
                                        $
                                        {Number(
                                            investment.value || 0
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

            {!isLoading &&
                investments.length === 0 &&
                !errorMessage && (
                    <div className="investment-empty-state">
                        <div className="investment-empty-icon">$</div>

                        <h3>No investments available</h3>

                        <p>
                            {hasLinkedBanks
                                ? 'Your linked bank has not shared any investment accounts yet. Try Refresh from Plaid.'
                                : 'Connect a bank on the Bank Accounts page. Its investment accounts (brokerage, 401(k), IRA) will appear here.'}
                        </p>
                    </div>
                )}

        </div>
    )
}

export default Investments