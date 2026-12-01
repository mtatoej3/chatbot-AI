import { Button } from 'primereact/button';
import { Checkbox } from 'primereact/checkbox';
import { Column } from 'primereact/column';
import { confirmDialog } from 'primereact/confirmdialog';
import { DataTable } from 'primereact/datatable';
import { Dialog } from 'primereact/dialog';
import { Dropdown } from 'primereact/dropdown';
import { InputSwitch } from 'primereact/inputswitch';
import { InputText } from 'primereact/inputtext';
import { Message } from 'primereact/message';
import { Password } from 'primereact/password';
import { TabPanel, TabView } from 'primereact/tabview';
import { Tag } from 'primereact/tag';
import { useCallback, useEffect, useState } from 'react';

import {
  createApiKey,
  createUser,
  getModels,
  listApiKeys,
  listUsers,
  revokeApiKey,
  updateUser,
} from '../api/auth';
import { useAuth } from '../hooks/useAuth';
import type { ApiKey, ApiKeyCreated, ModelsInfo, Role, Scope, User } from '../types/api';
import { formatDateTime } from '../utils/format';
import { notifyError, notifySuccess } from '../utils/notify';

const ROLES = [
  { label: 'Utente', value: 'user' },
  { label: 'Amministratore', value: 'admin' },
];

function UsersTab() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<Role>('user');

  const load = useCallback(() => listUsers().then((p) => setUsers(p.items)).catch(notifyError), []);
  useEffect(() => {
    load();
  }, [load]);

  const create = async () => {
    try {
      await createUser(email, password, role);
      notifySuccess('Utente creato');
      setOpen(false);
      setEmail('');
      setPassword('');
      setRole('user');
      load();
    } catch (err) {
      notifyError(err);
    }
  };

  const patch = async (u: User, p: { role?: Role; is_active?: boolean }) => {
    try {
      await updateUser(u.id, p);
      load();
    } catch (err) {
      notifyError(err);
    }
  };

  return (
    <>
      <div className="tab-toolbar">
        <Button label="Nuovo utente" icon="pi pi-user-plus" onClick={() => setOpen(true)} />
      </div>
      <DataTable value={users} dataKey="id" emptyMessage="Nessun utente">
        <Column field="email" header="Email" />
        <Column
          header="Ruolo"
          body={(u: User) => (
            <Dropdown
              value={u.role}
              options={ROLES}
              disabled={u.id === me?.id}
              onChange={(e) => patch(u, { role: e.value })}
            />
          )}
        />
        <Column
          header="Attivo"
          body={(u: User) => (
            <InputSwitch
              checked={u.is_active}
              disabled={u.id === me?.id}
              onChange={(e) => patch(u, { is_active: Boolean(e.value) })}
            />
          )}
        />
        <Column header="Creato" body={(u: User) => formatDateTime(u.created_at)} />
      </DataTable>
      <Dialog
        header="Nuovo utente"
        visible={open}
        onHide={() => setOpen(false)}
        style={{ width: 420 }}
        footer={<Button label="Crea" icon="pi pi-check" onClick={create} disabled={!email || password.length < 10} />}
      >
        <div className="form-grid">
          <label className="field-label" htmlFor="u-email">
            Email
          </label>
          <InputText id="u-email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <label className="field-label" htmlFor="u-pass">
            Password (minimo 10 caratteri)
          </label>
          <Password inputId="u-pass" value={password} onChange={(e) => setPassword(e.target.value)} toggleMask />
          <label className="field-label">Ruolo</label>
          <Dropdown value={role} options={ROLES} onChange={(e) => setRole(e.value)} />
        </div>
      </Dialog>
    </>
  );
}

function ApiKeysTab() {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [scopes, setScopes] = useState<Scope[]>(['read']);
  const [created, setCreated] = useState<ApiKeyCreated | null>(null);

  const load = useCallback(() => listApiKeys().then(setKeys).catch(notifyError), []);
  useEffect(() => {
    load();
  }, [load]);

  const toggleScope = (s: Scope, on: boolean) =>
    setScopes((cur) => (on ? Array.from(new Set([...cur, s])) : cur.filter((x) => x !== s)));

  const create = async () => {
    try {
      const k = await createApiKey(name, scopes);
      setCreated(k);
      setOpen(false);
      setName('');
      setScopes(['read']);
      load();
    } catch (err) {
      notifyError(err);
    }
  };

  const revoke = (k: ApiKey) =>
    confirmDialog({
      header: 'Revocare la chiave?',
      message: `I sistemi che usano «${k.name}» perderanno l'accesso entro pochi secondi.`,
      acceptLabel: 'Revoca',
      rejectLabel: 'Annulla',
      acceptClassName: 'p-button-danger',
      accept: async () => {
        try {
          await revokeApiKey(k.id);
          notifySuccess('Chiave revocata');
          load();
        } catch (err) {
          notifyError(err);
        }
      },
    });

  return (
    <>
      <div className="tab-toolbar">
        <Button label="Nuova API key" icon="pi pi-key" onClick={() => setOpen(true)} />
      </div>
      <DataTable value={keys} dataKey="id" emptyMessage="Nessuna API key">
        <Column field="name" header="Nome" />
        <Column header="Prefisso" body={(k: ApiKey) => <code>{k.key_prefix}…</code>} />
        <Column
          header="Scope"
          body={(k: ApiKey) => (
            <div className="chips">
              {k.scopes.map((s) => (
                <Tag key={s} value={s === 'read' ? 'lettura' : 'scrittura'} />
              ))}
            </div>
          )}
        />
        <Column header="Creata" body={(k: ApiKey) => formatDateTime(k.created_at)} />
        <Column header="Ultimo uso" body={(k: ApiKey) => formatDateTime(k.last_used_at)} />
        <Column
          header="Stato"
          body={(k: ApiKey) =>
            k.revoked_at ? <Tag severity="danger" value="Revocata" /> : <Tag severity="success" value="Attiva" />
          }
        />
        <Column
          body={(k: ApiKey) =>
            !k.revoked_at && (
              <Button icon="pi pi-ban" text severity="danger" tooltip="Revoca" aria-label="Revoca" onClick={() => revoke(k)} />
            )
          }
        />
      </DataTable>

      <Dialog
        header="Nuova API key"
        visible={open}
        onHide={() => setOpen(false)}
        style={{ width: 420 }}
        footer={<Button label="Crea" icon="pi pi-check" onClick={create} disabled={!name.trim() || !scopes.length} />}
      >
        <div className="form-grid">
          <label className="field-label" htmlFor="k-name">
            Nome del sistema esterno
          </label>
          <InputText id="k-name" value={name} onChange={(e) => setName(e.target.value)} />
          <span className="field-label">Scope</span>
          <div className="scopes">
            <label>
              <Checkbox checked={scopes.includes('read')} onChange={(e) => toggleScope('read', Boolean(e.checked))} />{' '}
              lettura
            </label>
            <label>
              <Checkbox
                checked={scopes.includes('write')}
                onChange={(e) => toggleScope('write', Boolean(e.checked))}
              />{' '}
              scrittura
            </label>
          </div>
        </div>
      </Dialog>

      <Dialog
        header="Chiave creata"
        visible={created !== null}
        onHide={() => setCreated(null)}
        style={{ width: 560 }}
        closable
      >
        {created && (
          <>
            <Message severity="warn" text="Copia ora la chiave: non sarà più mostrata." className="w-full mb-3" />
            <div className="key-box">
              <code data-testid="new-api-key">{created.key}</code>
              <Button
                icon="pi pi-copy"
                text
                aria-label="Copia"
                onClick={() => navigator.clipboard.writeText(created.key).then(() => notifySuccess('Copiata'))}
              />
            </div>
            <p className="muted small">
              Uso: header <code>X-API-Key: {created.key_prefix}…</code> sulle API <code>/api/v1/*</code>.
            </p>
          </>
        )}
      </Dialog>
    </>
  );
}

function ModelsTab() {
  const [info, setInfo] = useState<ModelsInfo | null>(null);
  useEffect(() => {
    getModels().then(setInfo).catch(notifyError);
  }, []);
  if (!info) return <p className="muted">Caricamento…</p>;
  const status = (m: string) =>
    info.available[m] ? <Tag severity="success" value="disponibile" /> : <Tag severity="warning" value="non scaricato" />;
  return (
    <dl className="sys-meta">
      <dt>Modello di chat</dt>
      <dd>
        <code>{info.chat_model}</code> {status(info.chat_model)}
      </dd>
      <dt>Modello di embedding</dt>
      <dd>
        <code>{info.embed_model}</code> {status(info.embed_model)} · dimensione {info.embed_dim}
      </dd>
      <dt>Configurazione</dt>
      <dd className="muted">{info.note}</dd>
    </dl>
  );
}

/** Amministrazione: utenti, API key (RF-03) e modelli. */
export function AdminPage() {
  return (
    <section>
      <header className="page-header">
        <h2>Amministrazione</h2>
      </header>
      <TabView>
        <TabPanel header="Utenti" leftIcon="pi pi-users mr-2">
          <UsersTab />
        </TabPanel>
        <TabPanel header="API key" leftIcon="pi pi-key mr-2">
          <ApiKeysTab />
        </TabPanel>
        <TabPanel header="Modelli" leftIcon="pi pi-server mr-2">
          <ModelsTab />
        </TabPanel>
      </TabView>
    </section>
  );
}
