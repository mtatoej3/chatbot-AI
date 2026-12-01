import { Button } from 'primereact/button';
import { Menubar } from 'primereact/menubar';
import type { MenuItem } from 'primereact/menuitem';
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom';

import { useAuth } from '../hooks/useAuth';

export function RequireAuth() {
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Layout />;
}

function Layout() {
  const { user, isAdmin, logout } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const item = (label: string, icon: string, to: string): MenuItem => ({
    label,
    icon,
    command: () => navigate(to),
    className: pathname.startsWith(to) ? 'menu-active' : undefined,
  });

  const items: MenuItem[] = [
    item('Chat', 'pi pi-comments', '/chat'),
    item('Documenti', 'pi pi-file', '/documenti'),
    ...(isAdmin ? [item('Amministrazione', 'pi pi-cog', '/admin')] : []),
  ];

  return (
    <div className="app-shell">
      <Menubar
        model={items}
        start={
          <span className="brand" onClick={() => navigate('/chat')}>
            <i className="pi pi-bolt" /> Piattaforma AI
          </span>
        }
        end={
          <div className="user-box">
            <span className="muted">
              {user?.email}
              {isAdmin && ' · admin'}
            </span>
            <Button
              icon="pi pi-sign-out"
              label="Esci"
              text
              size="small"
              onClick={() => {
                logout();
                navigate('/login');
              }}
            />
          </div>
        }
      />
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
