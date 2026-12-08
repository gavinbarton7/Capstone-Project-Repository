import { useEffect, useState } from 'react'
import { getInvestments, refreshInvestments } from '../api'

function formatCurrency(value) {
    return Number(value || 0).toLocaleString('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    })
}

function formatQuantity(value) {
    return Number(value || 0).toLocaleString('en-US', {
        minimumFractionDigits: 0,
        maximumFractionDigits: 4
    })
}

function Investments() {
    const [investments, setInvestments] = useState([])
    const [isLoading, setIsLoading] = useState(true)
    const [errorMessage, setErrorMessage] = useState('')
    const [noticeMessage, setNoticeMessage] = useState('')
    const [hasLinkedBanks, setHasLinkedBanks] = useState(false)
    const [lastUpdated, setLastUpdated] = useState('')
    const [isRefreshing, setIsRefreshing] = useState(false)

    function applyInvestments(data) {
        setInvestments(data.investments || [])
        setHasLinkedBanks(Boolean(data.has_linked_banks))
        setLastUpdated(data.last_updated_display || '')
        setErrorMessage('')
    }

    function showLoadError(error) {
        console.error('Unable to load investments:', error)
        setErrorMessage(
            error.message || 'Unable to load investments.'
        )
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

            const problems = (result.errors || []).map(
                problem =>
                    `${problem.institution || 'Bank'}: ${problem.message}`
            )

            setNoticeMessage(problems.join(' '))

            const updatedInvestments = await getInvestments()
            applyInvestments(updatedInvestments)
        } catch (error) {
            setErrorMessage(
                error.message || 'Unable to refresh investments.'
            )
        } finally {
            setIsRefreshing(false)
        }
    }

    const totalValue = investments.reduce(
        (total, investment) =>
            total + Number(investment.value || 0),
        0
    )

    const totalHoldings = investments.reduce(
        (total, investment) =>
            total +
            (Array.isArray(investment.holdings)
                ? investment.holdings.length
                : 0),
        0
    )

    return (
        <div className="dashboard-content investments-page">

            <div className="dashboard-heading">
                <div>
                    <h1>Investments</h1>

                    <p>
                        Track your connected investment accounts and holdings.
                        {lastUpdated &&
                            ` Last updated ${lastUpdated}.`}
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
                            {isRefreshing
                                ? 'Refreshing...'
                                : 'Refresh from Plaid'}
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
                                {formatCurrency(totalValue)}
                            </h2>
                        </div>

                        <div className="investment-summary-count">
                            <strong>
                                {investments.length}
                            </strong>

                            <span>
                                {investments.length === 1
                                    ? 'Investment'
                                    : 'Investments'}
                            </span>
                        </div>
                    </div>

                    <div className="investment-grid">
                        {investments.map(
                            (investment, index) => (
                                <div
                                    className="investment-card"
                                    key={
                                        investment.id ||
                                        index
                                    }
                                >
                                    <div className="investment-card-top">
                                        <div>
                                            <span className="investment-card-label">
                                                Investment
                                            </span>

                                            <h3>
                                                {investment.name ||
                                                    'Investment'}
                                            </h3>
                                        </div>

                                        {investment.type && (
                                            <span className="investment-badge">
                                                {
                                                    investment.type
                                                }
                                            </span>
                                        )}
                                    </div>

                                    {investment.symbol && (
                                        <div className="investment-symbol">
                                            {
                                                investment.symbol
                                            }
                                        </div>
                                    )}

                                    <div className="investment-value-section">
                                        <span>
                                            Current value
                                        </span>

                                        <strong>
                                            {formatCurrency(
                                                investment.value
                                            )}
                                        </strong>
                                    </div>
                                </div>
                            )
                        )}
                    </div>

                    {totalHoldings > 0 && (
                        <div className="holdings-section">

                            <div className="holdings-section-heading">
                                <div>
                                    <h2>Holdings</h2>

                                    <p>
                                        Individual investments
                                        across your connected
                                        accounts.
                                    </p>
                                </div>

                                <span>
                                    {totalHoldings}{' '}
                                    {totalHoldings === 1
                                        ? 'holding'
                                        : 'total holdings'}
                                </span>
                            </div>

                            {investments.map(
                                (
                                    investment,
                                    investmentIndex
                                ) => {
                                    const holdings =
                                        Array.isArray(
                                            investment.holdings
                                        )
                                            ? investment.holdings
                                            : []

                                    if (
                                        holdings.length === 0
                                    ) {
                                        return null
                                    }

                                    return (
                                        <div
                                            className="holdings-account-group"
                                            key={
                                                investment.id ||
                                                investmentIndex
                                            }
                                        >
                                            <div className="holdings-account-heading">
                                                <div>
                                                    <h3>
                                                        {investment.name ||
                                                            'Investment'}
                                                    </h3>

                                                    <span>
                                                        {
                                                            holdings.length
                                                        }{' '}
                                                        {holdings.length ===
                                                        1
                                                            ? 'holding'
                                                            : 'holdings'}
                                                    </span>
                                                </div>

                                                <strong>
                                                    {formatCurrency(
                                                        investment.value
                                                    )}
                                                </strong>
                                            </div>

                                            <div className="holdings-table">

                                                <div className="holdings-table-header">
                                                    <span>
                                                        Investment
                                                    </span>

                                                    <span>
                                                        Quantity
                                                    </span>

                                                    <span>
                                                        Price
                                                    </span>

                                                    <span>
                                                        Cost basis
                                                    </span>

                                                    <span>
                                                        Value
                                                    </span>

                                                    <span>
                                                        Gain / loss
                                                    </span>
                                                </div>

                                                {holdings.map(
                                                    (
                                                        holding,
                                                        holdingIndex
                                                    ) => {
                                                        const name =
                                                            holding.name ||
                                                            holding.security_name ||
                                                            'Holding'

                                                        const ticker =
                                                            holding.ticker ||
                                                            holding.ticker_symbol ||
                                                            holding.symbol ||
                                                            ''

                                                        const price =
                                                            holding.price ??
                                                            holding.current_price

                                                        const value =
                                                            holding.value ??
                                                            holding.current_value

                                                        const costBasis =
                                                            holding.cost_basis

                                                        let gain =
                                                            holding.gain

                                                        if (
                                                            gain ==
                                                            null &&
                                                            costBasis !=
                                                            null &&
                                                            value !=
                                                            null
                                                        ) {
                                                            gain =
                                                                Number(
                                                                    value
                                                                ) -
                                                                Number(
                                                                    costBasis
                                                                )
                                                        }

                                                        return (
                                                            <div
                                                                className="holdings-table-row"
                                                                key={
                                                                    holding.id ||
                                                                    holding.security_id ||
                                                                    holdingIndex
                                                                }
                                                            >
                                                                <div className="holding-name">
                                                                    <strong>
                                                                        {
                                                                            name
                                                                        }
                                                                    </strong>

                                                                    <span>
                                                                        {
                                                                            ticker
                                                                        }

                                                                        {ticker &&
                                                                            holding.type &&
                                                                            ' • '}

                                                                        {holding.type ||
                                                                            ''}
                                                                    </span>
                                                                </div>

                                                                <span>
                                                                    {formatQuantity(
                                                                        holding.quantity
                                                                    )}
                                                                </span>

                                                                <span>
                                                                    {formatCurrency(
                                                                        price
                                                                    )}
                                                                </span>

                                                                <span>
                                                                    {costBasis !=
                                                                    null
                                                                        ? formatCurrency(
                                                                            costBasis
                                                                        )
                                                                        : '—'}
                                                                </span>

                                                                <strong>
                                                                    {formatCurrency(
                                                                        value
                                                                    )}
                                                                </strong>

                                                                <strong
                                                                    className={
                                                                        gain !=
                                                                        null &&
                                                                        Number(
                                                                            gain
                                                                        ) <
                                                                        0
                                                                            ? 'investment-gain-negative'
                                                                            : 'investment-gain-positive'
                                                                    }
                                                                >
                                                                    {gain !=
                                                                    null
                                                                        ? `${Number(gain) > 0 ? '+' : ''}${formatCurrency(gain)}`
                                                                        : '—'}
                                                                </strong>
                                                            </div>
                                                        )
                                                    }
                                                )}
                                            </div>
                                        </div>
                                    )
                                }
                            )}
                        </div>
                    )}
                </>
            )}

            {!isLoading &&
                investments.length === 0 &&
                !errorMessage && (
                    <div className="investment-empty-state">

                        <div className="investment-empty-icon">
                            $
                        </div>

                        <h3>
                            No investments available
                        </h3>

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