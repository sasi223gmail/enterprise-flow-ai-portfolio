export interface AuthenticatedSession {
  authenticated: true
  user: {
    display_name: string
    email: string
  }
  organization: {
    code: string
    name: string
  }
}

export async function getSession(): Promise<AuthenticatedSession | null> {
  const response = await fetch('/api/v1/auth/session', {
    method: 'GET',
    credentials: 'include',
    headers: {
      Accept: 'application/json',
    },
  })

  if (response.status === 401) {
    return null
  }

  if (!response.ok) {
    throw new Error(
      response.status === 403
        ? 'Your account does not have access to this application.'
        : 'Unable to verify your sign-in session. Please try again.',
    )
  }

  return (await response.json()) as AuthenticatedSession
}
