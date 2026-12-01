import { useEffect, useState } from 'react'

function UserPanel() {
    const [user, setUser] = useState(null)
    const [photo, setPhoto] = useState(null)


    function loadSavedProfile() {
        try {
            const storedProfile =
                localStorage.getItem('money-profile')

            const savedProfile = storedProfile
                ? JSON.parse(storedProfile)
                : {}

            setUser(currentUser => ({
                ...currentUser,
                first_name:
                    savedProfile.firstName ||
                    currentUser?.first_name ||
                    currentUser?.firstName ||
                    '',
                last_name:
                    savedProfile.lastName ||
                    currentUser?.last_name ||
                    currentUser?.lastName ||
                    ''
            }))

            const savedPhoto =
                localStorage.getItem('money-profile-photo')

            setPhoto(savedPhoto || null)
        } catch (error) {
            console.error(
                'Unable to load saved profile:',
                error
            )
        }
    }

    useEffect(() => {
        async function loadUser() {
            try {
                const response = await fetch('/api/auth/me', {
                    credentials: 'include'
                })

                if (response.ok) {
                    const data = await response.json()
                    const currentUser = data.user || data

                    let savedProfile = {}

                    try {
                        const storedProfile =
                            localStorage.getItem(
                                'money-profile'
                            )

                        savedProfile = storedProfile
                            ? JSON.parse(storedProfile)
                            : {}
                    } catch {
                        savedProfile = {}
                    }

                    setUser({
                        ...currentUser,
                        first_name:
                            savedProfile.firstName ||
                            currentUser.first_name ||
                            currentUser.firstName ||
                            '',
                        last_name:
                            savedProfile.lastName ||
                            currentUser.last_name ||
                            currentUser.lastName ||
                            ''
                    })

                    const savedPhoto =
                        localStorage.getItem(
                            'money-profile-photo'
                        )

                    setPhoto(savedPhoto || null)
                }
            } catch (error) {
                console.error(
                    'Unable to load user:',
                    error
                )
            }
        }

        loadUser()
    }, [])


    useEffect(() => {
        function handleProfileUpdated() {
            loadSavedProfile()
        }

        window.addEventListener(
            'profile-updated',
            handleProfileUpdated
        )

        return () => {
            window.removeEventListener(
                'profile-updated',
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

        </aside>
    )
}

export default UserPanel