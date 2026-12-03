import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getProfile, logoutUser, PROFILE_UPDATED_EVENT } from '../../api'

function UserPanel() {
    const navigate = useNavigate()
    const [isLoggingOut, setIsLoggingOut] = useState(false)
    const [logoutError, setLogoutError] = useState('')
    const [user, setUser] = useState(null)
    const [photo, setPhoto] = useState(null)

    // The name and picture come from the saved profile in the backend, so they are the
    // same on every device and after signing in again.
    function showProfile(profile) {
        setUser({
            first_name: profile.first_name || '',
            last_name: profile.last_name || '',
            email: profile.email || ''
        })

        setPhoto(profile.photo || null)
    }

    useEffect(() => {
        getProfile()
            .then(({ profile }) => showProfile(profile))
            .catch(error => {
                console.error('Unable to load user:', error)
            })
    }, [])

    // The Profile page announces a saved profile, so the name and picture update right away
    useEffect(() => {
        function handleProfileUpdated(event) {
            if (event.detail) {
                showProfile(event.detail)
            }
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

            <div className="user-panel-footer">
                {logoutError && (
                    <span className="user-panel-error">
                        {logoutError}
                    </span>
                )}

                <button
                    type="button"
                    className="user-panel-logout"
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