import { useEffect, useState } from 'react'

function Investments() {
    const [investments, setInvestments] = useState([])
    const [isLoading, setIsLoading] = useState(true)
    const [errorMessage, setErrorMessage] = useState('')

    useEffect(() => {
        async function loadInvestments() {
            try {
                const response = await fetch('/api/plaid/investments', {
                    credentials: 'include'
                })

                if (!response.ok) {
                    setInvestments([])
                    return
                }

                const data = await response.json()
                setInvestments(data.investments || [])
            } catch (error) {
                console.error('Unable to load investments:', error)
                setErrorMessage('Unable to load investments.')
            } finally {
                setIsLoading(false)
            }
        }

        loadInvestments()
    }, [])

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
                    </p>
                </div>
            </div>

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
                            Your connected investment accounts will appear
                            here once investment data is available.
                        </p>
                    </div>
                )}

        </div>
    )
}

export default Investments