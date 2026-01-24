import { createFileRoute } from "@tanstack/react-router"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { type ChangeEvent, useMemo, useState } from "react"
import { Copy, MoreHorizontal, Plus, RefreshCw, Trash2 } from "lucide-react"

import { OpenAPI } from "@/client"
import { request } from "@/client/core/request"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import useCustomToast from "@/hooks/useCustomToast"
import { useCopyToClipboard } from "@/hooks/useCopyToClipboard"
import { handleError } from "@/utils"

type BrowserStatus = "pending" | "running" | "sleeping" | "stopped" | "error"

type BrowserInstancePublic = {
  idle_timeout_seconds?: number
  max_lifetime_seconds?: number
  browser_config?: Record<string, unknown> | null
  id: string
  status: BrowserStatus
  websocket_url: string | null
  process_id: number | null
  cdp_port: number | null
  error_message: string | null
  created_at: string
  updated_at: string
  last_activity_at: string
  expires_at: string | null
}

type BrowserInstancesPublic = {
  data: BrowserInstancePublic[]
  count: number
}

type BrowserInstanceCreate = {
  idle_timeout_seconds?: number
  max_lifetime_seconds?: number
  browser_config?: Record<string, unknown> | null
}

const listBrowsers = () =>
  request<BrowserInstancesPublic>(OpenAPI, {
    method: "GET",
    url: "/api/v1/browsers/",
    query: { limit: 100 },
  })

const createBrowser = (requestBody: BrowserInstanceCreate) =>
  request<BrowserInstancePublic>(OpenAPI, {
    method: "POST",
    url: "/api/v1/browsers/",
    body: requestBody,
    mediaType: "application/json",
  })

const keepaliveBrowser = (browserId: string) =>
  request<BrowserInstancePublic>(OpenAPI, {
    method: "POST",
    url: "/api/v1/browsers/{browser_id}/keepalive",
    path: { browser_id: browserId },
  })

const restartBrowser = (browserId: string) =>
  request<BrowserInstancePublic>(OpenAPI, {
    method: "POST",
    url: "/api/v1/browsers/{browser_id}/restart",
    path: { browser_id: browserId },
  })

const deleteBrowser = (browserId: string) =>
  request<{ message: string }>(OpenAPI, {
    method: "DELETE",
    url: "/api/v1/browsers/{browser_id}",
    path: { browser_id: browserId },
  })

export const Route = createFileRoute("/_layout/browsers")({
  component: BrowsersPage,
  head: () => ({
    meta: [{ title: "Browsers - FastAPI Cloud" }],
  }),
})

function BrowsersPage() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [idleTimeout, setIdleTimeout] = useState(300)
  const [maxLifetime, setMaxLifetime] = useState(3600)
  const [, copy] = useCopyToClipboard()

  const { data, isLoading } = useQuery({
    queryKey: ["browsers"],
    queryFn: listBrowsers,
    refetchInterval: 2500,
  })

  const activeCount = useMemo(
    () => data?.data.filter((browser) => browser.status === "running").length ?? 0,
    [data],
  )

  const createMutation = useMutation({
    mutationFn: createBrowser,
    onSuccess: () => {
      showSuccessToast("Browser created")
      setIsCreateOpen(false)
      queryClient.invalidateQueries({ queryKey: ["browsers"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const keepaliveMutation = useMutation({
    mutationFn: keepaliveBrowser,
    onSuccess: () => {
      showSuccessToast("Keepalive sent")
      queryClient.invalidateQueries({ queryKey: ["browsers"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const restartMutation = useMutation({
    mutationFn: restartBrowser,
    onSuccess: () => {
      showSuccessToast("Browser restarting")
      queryClient.invalidateQueries({ queryKey: ["browsers"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const deleteMutation = useMutation({
    mutationFn: deleteBrowser,
    onSuccess: () => {
      showSuccessToast("Browser terminated")
      queryClient.invalidateQueries({ queryKey: ["browsers"] })
    },
    onError: handleError.bind(showErrorToast),
  })

  const onCreate = () => {
    createMutation.mutate({
      idle_timeout_seconds: idleTimeout,
      max_lifetime_seconds: maxLifetime,
      browser_config: {},
    })
  }

  const copyToClipboard = async (value: string) => {
    const copied = await copy(value)
    if (copied) {
      showSuccessToast("Copied to clipboard")
    } else {
      showErrorToast("Copy failed")
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Browser Instances</h1>
          <p className="text-muted-foreground">
            Create, monitor, and control isolated headless browsers.
          </p>
        </div>
        <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
          <DialogTrigger asChild>
            <Button>
              <Plus className="mr-2 h-4 w-4" />
              New Browser
            </Button>
          </DialogTrigger>
          <DialogContent className="sm:max-w-md">
            <DialogHeader>
              <DialogTitle>Create Browser</DialogTitle>
              <DialogDescription>
                Tune the idle timeout and maximum lifetime.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-2">
              <div className="grid gap-2">
                <Label htmlFor="idle-timeout">Idle timeout (seconds)</Label>
                <Input
                  id="idle-timeout"
                  type="number"
                  min={60}
                  max={3600}
                  value={idleTimeout}
                  onChange={(event: ChangeEvent<HTMLInputElement>) =>
                    setIdleTimeout(Number(event.target.value || 0))
                  }
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="max-lifetime">Max lifetime (seconds)</Label>
                <Input
                  id="max-lifetime"
                  type="number"
                  min={300}
                  max={86400}
                  value={maxLifetime}
                  onChange={(event: ChangeEvent<HTMLInputElement>) =>
                    setMaxLifetime(Number(event.target.value || 0))
                  }
                />
              </div>
            </div>
            <DialogFooter>
              <Button
                onClick={onCreate}
                disabled={createMutation.isPending}
              >
                Create Browser
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Running</CardTitle>
            <RefreshCw className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-semibold">{activeCount}</div>
            <p className="text-xs text-muted-foreground">
              {data?.data.length ?? 0} total instances
            </p>
          </CardContent>
        </Card>
      </div>

      <div className="rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>ID</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>WebSocket</TableHead>
              <TableHead>Expires</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center">
                  Loading browsers...
                </TableCell>
              </TableRow>
            ) : data?.data.length ? (
              data.data.map((browser) => (
                <BrowserRow
                  key={browser.id}
                  browser={browser}
                  onCopy={copyToClipboard}
                  onKeepalive={keepaliveMutation.mutate}
                  onRestart={restartMutation.mutate}
                  onDelete={deleteMutation.mutate}
                />
              ))
            ) : (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center">
                  No browsers yet. Create one to get started.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

function BrowserRow({
  browser,
  onCopy,
  onKeepalive,
  onRestart,
  onDelete,
}: {
  browser: BrowserInstancePublic
  onCopy: (value: string) => void
  onKeepalive: (id: string) => void
  onRestart: (id: string) => void
  onDelete: (id: string) => void
}) {
  return (
    <TableRow>
      <TableCell className="font-mono text-xs">
        {browser.id.slice(0, 8)}...
      </TableCell>
      <TableCell>
        <StatusBadge status={browser.status} />
      </TableCell>
      <TableCell>
        {browser.websocket_url ? (
          <div className="flex items-center gap-2">
            <code className="line-clamp-1 max-w-[240px] rounded bg-muted px-2 py-1 text-xs">
              {browser.websocket_url}
            </code>
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7"
              onClick={() => onCopy(browser.websocket_url ?? "")}
            >
              <Copy className="h-3.5 w-3.5" />
            </Button>
          </div>
        ) : (
          <span className="text-muted-foreground">—</span>
        )}
      </TableCell>
      <TableCell>{formatExpires(browser.expires_at)}</TableCell>
      <TableCell className="text-right">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8">
              <MoreHorizontal className="h-4 w-4" />
              <span className="sr-only">Open menu</span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onClick={() => onCopy(browser.id)}>
              Copy ID
            </DropdownMenuItem>
            <DropdownMenuItem
              disabled={browser.status === "stopped"}
              onClick={() => onKeepalive(browser.id)}
            >
              Keepalive
            </DropdownMenuItem>
            <DropdownMenuItem
              disabled={
                browser.status !== "stopped" && browser.status !== "error"
              }
              onClick={() => onRestart(browser.id)}
            >
              Restart
            </DropdownMenuItem>
            <DropdownMenuItem
              className="text-destructive focus:text-destructive"
              disabled={browser.status === "stopped"}
              onClick={() => onDelete(browser.id)}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              Terminate
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </TableCell>
    </TableRow>
  )
}

function StatusBadge({ status }: { status: BrowserStatus }) {
  switch (status) {
    case "running":
      return <Badge>running</Badge>
    case "pending":
      return <Badge variant="secondary">pending</Badge>
    case "sleeping":
      return <Badge variant="outline">sleeping</Badge>
    case "error":
      return <Badge variant="destructive">error</Badge>
    case "stopped":
      return <Badge variant="secondary">stopped</Badge>
    default:
      return <Badge variant="outline">{status}</Badge>
  }
}

function formatExpires(expiresAt: string | null) {
  if (!expiresAt) {
    return "—"
  }

  const target = new Date(expiresAt).getTime()
  const diff = target - Date.now()
  if (Number.isNaN(target)) {
    return "—"
  }
  if (diff <= 0) {
    return "expired"
  }

  const minutes = Math.floor(diff / 60000)
  if (minutes < 60) {
    return `${minutes}m`
  }

  const hours = Math.floor(minutes / 60)
  if (hours < 24) {
    return `${hours}h ${minutes % 60}m`
  }

  const days = Math.floor(hours / 24)
  return `${days}d ${hours % 24}h`
}
