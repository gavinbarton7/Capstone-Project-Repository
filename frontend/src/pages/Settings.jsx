import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getAccounts, getSettings, updateSettings } from '../api'

const defaultSettings = {
    emailNotifications: true,
    budgetAlerts: true
}

function Settings() {
    const navigate = useNavigate()

    const [activeTab, setActiveTab] = useState('notifications')

    // Saved per account in the backend (GET/PUT /api/settings), not in localStorage
    const [settings, setSettings] = useState(defaultSettings)
    const [settingsError, setSettingsError] = useState('')

    // Saved cards/accounts from the backend (GET /api/accounts)
    const [bankAccounts, setBankAccounts] = useState([])

    useEffect(() => {
        async function loadSettings() {
            try {
                const { settings: saved } = await getSettings()
                setSettings({
                    emailNotifications: Boolean(saved.email_notifications),
                    budgetAlerts: Boolean(saved.budget_alerts)
                })
            } catch (error) {
                setSettingsError(error.message)
            }
        }

        async function loadAccounts() {
            try {
                const data = await getAccounts()
                setBankAccounts(data.accounts || [])
            } catch {
                setBankAccounts([])
            }
        }

        loadSettings()
        loadAccounts()
    }, [])

    async function updateSetting(name, value) {
        const previous = settings

        setSettings(prev => ({
            ...prev,
            [name]: value
        }))
        setSettingsError('')

        try {
            await updateSettings({ [name]: value })
        } catch (error) {
            setSettings(previous)          // put it back: it was not saved
            setSettingsError(error.message)
        }
    }

    const totalBankBalance =
        bankAccounts
            .filter(account => account.kind !== 'credit_card')
            .reduce(
            (total, account) =>
                total +
                Number(
                    account.current_balance || 0
                ),
            0
        )

    return (
        <div className="settings-page">

            <div className="settings-banner">
                <div className="settings-banner-top" />

                <div className="settings-banner-content">
                    <div>
                        <h1>Settings</h1>

                        <p>
                            Manage your notifications and
                            connected accounts.
                        </p>
                    </div>
                </div>
            </div>

            <div className="settings-content">

                <div className="settings-tabs">

                    <button
                        type="button"
                        className={
                            activeTab === 'notifications'
                                ? 'active'
                                : ''
                        }
                        onClick={() =>
                            setActiveTab(
                                'notifications'
                            )
                        }
                    >
                        Notifications
                    </button>

                    <button
                        type="button"
                        className={
                            activeTab === 'bank'
                                ? 'active'
                                : ''
                        }
                        onClick={() =>
                            setActiveTab('bank')
                        }
                    >
                        Connected bank
                    </button>

                </div>

                {activeTab === 'notifications' && (
                    <div className="settings-card">

                        <div className="settings-card-heading">
                            <h2>Notifications</h2>

                            <p>
                                Choose which alerts you want to
                                receive.
                            </p>
                        </div>

                        <div className="settings-toggle-list">

                            <div className="settings-toggle-row">

                                <div>
                                    <strong>
                                        Email notifications
                                    </strong>

                                    <p>
                                        Receive important account
                                        updates by email.
                                    </p>
                                </div>

                                <label className="settings-switch">

                                    <input
                                        type="checkbox"
                                        checked={
                                            settings.emailNotifications
                                        }
                                        onChange={event =>
                                            updateSetting(
                                                'emailNotifications',
                                                event.target.checked
                                            )
                                        }
                                    />

                                    <span className="settings-slider" />

                                </label>

                            </div>

                            <div className="settings-toggle-row">

                                <div>
                                    <strong>
                                        Budget alerts
                                    </strong>

                                    <p>
                                        Get notified when your
                                        spending approaches a
                                        budget limit.
                                    </p>
                                </div>

                                <label className="settings-switch">

                                    <input
                                        type="checkbox"
                                        checked={
                                            settings.budgetAlerts
                                        }
                                        onChange={event =>
                                            updateSetting(
                                                'budgetAlerts',
                                                event.target.checked
                                            )
                                        }
                                    />

                                    <span className="settings-slider" />

                                </label>

                            </div>

                        </div>

                        <div className="settings-saved-note">
                            {settingsError ||
                                'Notification preferences save automatically to your account.'}
                        </div>

                    </div>
                )}

                {activeTab === 'bank' && (
                    <div className="settings-card">

                        <div className="settings-card-heading">
                            <h2>Connected bank</h2>

                            <p>
                                View and manage the financial
                                accounts connected through Plaid.
                            </p>
                        </div>

                        {bankAccounts.length > 0 ? (
                            <>
                                <div className="settings-bank-summary">

                                    <div>
                                        <span>
                                            Connected accounts
                                        </span>

                                        <strong>
                                            {
                                                bankAccounts.length
                                            }
                                        </strong>
                                    </div>

                                    <div>
                                        <span>
                                            Total bank balance
                                        </span>

                                        <strong>
                                            $
                                            {totalBankBalance.toLocaleString(
                                                'en-US',
                                                {
                                                    minimumFractionDigits: 2,
                                                    maximumFractionDigits: 2
                                                }
                                            )}
                                        </strong>
                                    </div>

                                </div>

                                <div className="settings-account-list">

                                    {bankAccounts.map(
                                        (account, index) => (
                                            <div
                                                className="settings-bank-row"
                                                key={
                                                    account.id ||
                                                    index
                                                }
                                            >

                                                <div className="settings-bank-icon">
                                                    $
                                                </div>

                                                <div className="settings-bank-info">

                                                    <strong>
                                                        {account.name ||
                                                            'Bank account'}
                                                    </strong>

                                                    <span>
                                                        {account.subtype ||
                                                            account.type ||
                                                            'Account'}

                                                        {account.mask
                                                            ? ` · •••• ${account.mask}`
                                                            : ''}
                                                    </span>

                                                </div>

                                                <strong className="settings-bank-balance">
                                                    $
                                                    {Number(
                                                        account.current_balance ||
                                                        0
                                                    ).toLocaleString(
                                                        'en-US',
                                                        {
                                                            minimumFractionDigits: 2,
                                                            maximumFractionDigits: 2
                                                        }
                                                    )}
                                                </strong>

                                            </div>
                                        )
                                    )}

                                </div>
                            </>
                        ) : (
                            <div className="settings-bank-empty">

                                <div className="settings-bank-empty-icon">
                                    $
                                </div>

                                <h3>
                                    No connected accounts
                                </h3>

                                <p>
                                    Connect a Plaid Sandbox account
                                    to begin viewing bank
                                    information.
                                </p>

                            </div>
                        )}

                        <div className="settings-divider" />

                        <div className="settings-action-row">

                            <div>
                                <strong>
                                    Bank accounts
                                </strong>

                                <p>
                                    Connect, refresh or disconnect
                                    your Plaid bank on the Bank
                                    Accounts page.
                                </p>
                            </div>

                            <button
                                type="button"
                                className="settings-green-button"
                                onClick={() =>
                                    navigate('/accounts')
                                }
                            >
                                Manage accounts
                            </button>

                        </div>

                    </div>
                )}

            </div>

        </div>
    )
}

export default Settings