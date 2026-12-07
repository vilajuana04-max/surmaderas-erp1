import React, { createContext, useContext, useState, useCallback } from 'react'
import { useAuth } from './AuthContext'

// Sucursal activa — separación total: el ERP opera en UNA sucursal por vez.
// - Usuario atado a sucursal (user.branch) → fijo a la suya (no puede cambiar).
// - Admin (sin branch) → elige con el selector; se recuerda en localStorage.
export type Branch = 'luro' | 'independencia'
const KEY = 'erp_active_branch'

interface BranchCtx {
  branch:    Branch
  branchId:  number        // 1 = Luro · 2 = Independencia
  setBranch: (b: Branch) => void
  canSwitch: boolean
}

const Ctx = createContext<BranchCtx | null>(null)

function readStored(): Branch {
  try { return localStorage.getItem(KEY) === 'independencia' ? 'independencia' : 'luro' }
  catch { return 'luro' }
}

export function BranchProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth()
  const forced: Branch | null =
    user?.branch === 'luro' || user?.branch === 'independencia' ? (user.branch as Branch) : null

  const [stored, setStored] = useState<Branch>(readStored)
  const branch: Branch = forced ?? stored

  const setBranch = useCallback((b: Branch) => {
    if (forced) return
    setStored(b)
    try { localStorage.setItem(KEY, b) } catch {}
  }, [forced])

  const value: BranchCtx = {
    branch,
    branchId:  branch === 'independencia' ? 2 : 1,
    setBranch,
    canSwitch: !forced,
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useBranch(): BranchCtx {
  const c = useContext(Ctx)
  if (!c) throw new Error('useBranch must be used inside <BranchProvider>')
  return c
}

export const branchLabel = (b: Branch) => (b === 'independencia' ? 'Independencia' : 'Luro')
