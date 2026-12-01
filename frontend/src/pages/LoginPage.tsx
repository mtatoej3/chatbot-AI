import { Button } from 'primereact/button';
import { InputText } from 'primereact/inputtext';
import { Message } from 'primereact/message';
import { Password } from 'primereact/password';
import { type FormEvent, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';

import { errorMessage } from '../api/client';
import { useAuth } from '../hooks/useAuth';

export function LoginPage() {
  const { login, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from ?? '/chat';
  if (isAuthenticated) return <Navigate to={from} replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-page">
      <form className="login-card" onSubmit={submit} aria-label="Accesso">
        <h1>
          <i className="pi pi-bolt" /> Piattaforma AI
        </h1>
        <p className="muted">Chat, documenti e metadati con modelli locali</p>
        <label className="field-label" htmlFor="email">
          Email
        </label>
        <InputText
          id="email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full"
          required
        />
        <label className="field-label" htmlFor="password">
          Password
        </label>
        <Password
          inputId="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          feedback={false}
          toggleMask
          autoComplete="current-password"
          className="w-full"
          inputClassName="w-full"
          required
        />
        {error && <Message severity="error" text={error} className="w-full" />}
        <Button type="submit" label="Accedi" icon="pi pi-sign-in" loading={busy} className="w-full" />
      </form>
    </div>
  );
}
