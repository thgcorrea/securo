import { useState, useEffect, useEffectEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { PluggyConnect } from 'react-pluggy-connect'
import { connections } from '@/lib/api'
import { invalidateFinancialQueries } from '@/lib/invalidate-queries'
import { toast } from 'sonner'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

interface BankConnectDialogProps {
  open: boolean
  onClose: () => void
  reconnectConnectionId?: string
  updateItemId?: string
  provider?: string
  supportsAssetSync?: boolean
}

export function BankConnectDialog({
  open,
  onClose,
  reconnectConnectionId,
  updateItemId,
  provider = 'pluggy',
  supportsAssetSync = false,
}: BankConnectDialogProps) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [connectToken, setConnectToken] = useState<string | null>(null)
  const [syncAssets, setSyncAssets] = useState(true)
  const [optionsConfirmed, setOptionsConfirmed] = useState(false)
  const [pluggyAccount, setPluggyAccount] = useState<string | undefined>(undefined)

  const isPluggy = provider === 'pluggy'

  // Which Pluggy credential sets (accounts) are configured. Only fetched for a
  // fresh Pluggy connect — reconnect reuses the item's own stored account.
  const { data: pluggyAccounts } = useQuery({
    queryKey: ['pluggy-accounts'],
    queryFn: connections.getPluggyAccounts,
    enabled: open && isPluggy && !reconnectConnectionId,
    staleTime: 5 * 60 * 1000,
  })

  const showAccountPicker = !!pluggyAccounts && pluggyAccounts.length > 1
  // Show the options step when we either prompt for asset-sync or need the
  // user to choose which Pluggy account to link.
  const needsInitialOptions =
    !reconnectConnectionId && (supportsAssetSync || showAccountPicker)

  const onTokenError = useEffectEvent(() => {
    toast.error(t('accounts.connectError'))
    onClose()
  })

  // Default the picker to the first configured account once loaded.
  useEffect(() => {
    if (showAccountPicker && pluggyAccount === undefined && pluggyAccounts) {
      setPluggyAccount(pluggyAccounts[0].key)
    }
  }, [showAccountPicker, pluggyAccounts, pluggyAccount])

  useEffect(() => {
    if (!open) {
      setConnectToken(null)
      setSyncAssets(true)
      setOptionsConfirmed(false)
      setPluggyAccount(undefined)
      return
    }

    if (needsInitialOptions && !optionsConfirmed) return

    let cancelled = false
    const fetchToken = async () => {
      try {
        const token = reconnectConnectionId
          ? await connections.getReconnectToken(reconnectConnectionId)
          : await connections.getConnectToken(provider, pluggyAccount)
        if (!cancelled) setConnectToken(token)
      } catch {
        if (!cancelled) {
          onTokenError()
        }
      }
    }
    fetchToken()

    return () => { cancelled = true }
  }, [open, reconnectConnectionId, provider, needsInitialOptions, optionsConfirmed, pluggyAccount])

  const handleSuccess = async (data: { item: { id: string } }) => {
    try {
      if (reconnectConnectionId) {
        await connections.sync(reconnectConnectionId)
      } else {
        await connections.handleCallback(
          data.item.id,
          provider,
          undefined,
          supportsAssetSync ? { sync_assets: syncAssets } : undefined,
          undefined,
          pluggyAccount,
        )
      }
      invalidateFinancialQueries(queryClient)
      queryClient.invalidateQueries({ queryKey: ['connections'] })
      toast.success(t('accounts.connected'))
    } catch {
      toast.error(t('accounts.connectError'))
    } finally {
      handleClose()
    }
  }

  const handleClose = () => {
    setConnectToken(null)
    setOptionsConfirmed(false)
    setPluggyAccount(undefined)
    onClose()
  }

  if (open && needsInitialOptions && !optionsConfirmed) {
    return (
      <Dialog open={open} onOpenChange={(v) => !v && handleClose()}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{t('connections.initialSyncSettings')}</DialogTitle>
            <p className="text-sm text-muted-foreground">{t('connections.initialSyncSettingsDesc')}</p>
          </DialogHeader>
          {showAccountPicker && pluggyAccount !== undefined && (
            <div className="space-y-1 rounded-lg border border-border p-3">
              <Label htmlFor="pluggy-account">{t('connections.pluggyAccount')}</Label>
              <p className="text-xs text-muted-foreground">{t('connections.pluggyAccountHint')}</p>
              <Select value={pluggyAccount} onValueChange={setPluggyAccount}>
                <SelectTrigger id="pluggy-account" className="mt-2">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {pluggyAccounts!.map((acc) => (
                    <SelectItem key={acc.key} value={acc.key}>
                      {acc.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}
          {supportsAssetSync && (
            <div className="flex items-start justify-between gap-4 rounded-lg border border-border p-3">
              <div className="space-y-1">
                <Label htmlFor="initial-sync-assets">{t('connections.syncAssets')}</Label>
                <p className="text-xs text-muted-foreground">{t('connections.syncAssetsHint')}</p>
              </div>
              <input
                id="initial-sync-assets"
                type="checkbox"
                checked={syncAssets}
                onChange={(e) => setSyncAssets(e.target.checked)}
                className="mt-1 h-4 w-4 rounded border-border text-primary focus:ring-primary"
              />
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={handleClose}>{t('common.cancel')}</Button>
            <Button onClick={() => setOptionsConfirmed(true)}>{t('connections.continueToConnector')}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    )
  }

  if (!open || !connectToken) return null

  return (
    <PluggyConnect
      connectToken={connectToken}
      updateItem={updateItemId}
      onSuccess={handleSuccess}
      onClose={handleClose}
      onError={() => {
        toast.error(t('accounts.connectError'))
        handleClose()
      }}
    />
  )
}
