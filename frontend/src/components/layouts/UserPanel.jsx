import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getProfile, logoutUser, PROFILE_UPDATED_EVENT } from '../../api'

function UserPanel() {
    const [user, setUser] = useState(null)
    const [photo, setPhoto] = useState(null)
    const [isLoggingOut, setIsLoggingOut] = useState(false)
    const [logoutError, setLogoutError] = useState('')
    const navigate = useNavigate()

    // Log out: shown at the bottom left of this sidebar on every page
    async function handleLogout() {
        setLogoutError('')
        setIsLoggingOut(true)
        try {
            await logoutUser()
            navigate('/login')
        } catch (error) {
            console.error('Unable to log out:', error)
            setLogoutError('Unable to log out. Please try again.')
            setIsLoggingOut(false)
        }
    }

    // Name and picture come from the backend (GET /api/profile) instead of
    // localStorage, and update when the Profile page saves.
    function showProfile(profile) {
        if (!profile) {
            return
        }
        setUser({
            first_name: profile.first_name || '',
            last_name: profile.last_name || '',
            email: profile.email || ''
        })
        setPhoto(profile.photo || null)
    }

    useEffect(() => {
        async function loadUser() {
            try {
                const { profile } = await getProfile()
                showProfile(profile)
            } catch (error) {
                console.error(
                    'Unable to load user:',
                    error
                )
            }
        }

        loadUser()

        function handleProfileUpdated(event) {
            showProfile(event.detail)
        }

        window.addEventListener(
            PROFILE_UPDATED_EVENT,
            handleProfileUpdated
        )

        return () => {
            window.removeEventListener(
                PROFILE_UPDATED_EVENT,
                handleProfileUpdated
            )
        }
    }, [])

    const firstName =
        user?.first_name ||
        user?.firstName ||
        ''

    const lastName =
        user?.last_name ||
        user?.lastName ||
        ''

    const fullName =
        `${firstName} ${lastName}`.trim() ||
        user?.name ||
        user?.email ||
        'User'

    const initials =
        firstName && lastName
            ? `${firstName[0]}${lastName[0]}`.toUpperCase()
            : fullName
                .split(' ')
                .map(word => word[0])
                .join('')
                .slice(0, 2)
                .toUpperCase()

    return (
        <aside className="user-panel">

            <div className="user-avatar">
                {photo ? (
                    <img
                        src={photo}
                        alt="Profile"
                        className="user-avatar-image"
                    />
                ) : (
                    initials
                )}
            </div>

            <strong>{fullName}</strong>

            <span className="account-type">
                Personal account
            </span>

            <button
                type="button"
                className="account-selector"
            >
                Owner account
            </button>

            <div className="user-panel-logout">
                {logoutError && (
                    <p className="user-panel-logout-error">
                        {logoutError}
                    </p>
                )}

                <button
                    type="button"
                    className="user-panel-logout-button"
                    onClick={handleLogout}
                    disabled={isLoggingOut}
                >
                    {isLoggingOut ? 'Logging out...' : 'Log out'}
                </button>
            </div>

        </aside>
    )
}

export default UserPanel