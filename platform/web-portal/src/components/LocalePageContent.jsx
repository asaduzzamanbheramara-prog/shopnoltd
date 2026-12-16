import { useEffect, useRef } from 'react'
import { useLocale, translate } from '../lib/i18n'

const SKIP_TEXT = 'SCRIPT,STYLE,NOSCRIPT,TEXTAREA,INPUT,SELECT,OPTION,PRE,CODE,SVG,[contenteditable="true"],[data-no-translate],.notranslate'

/**
 * Translates only exact, reviewed dictionary matches inside explicitly opted-in
 * public page content. Original text is retained so switching back to English
 * is reliable and React-authored text updates are not overwritten.
 */
export default function LocalePageContent({ children }) {
  const locale = useLocale()
  const rootRef = useRef(null)
  const originals = useRef(new WeakMap())
  const lastWritten = useRef(new WeakMap())

  useEffect(() => {
    const root = rootRef.current
    if (!root) return undefined

    const translateNode = node => {
      const parent = node.parentElement
      if (!parent || parent.closest(SKIP_TEXT)) return
      const current = node.nodeValue
      const last = lastWritten.current.get(node)
      if (!originals.current.has(node) || (last !== undefined && current !== last)) {
        originals.current.set(node, current)
      }
      const next = translate(originals.current.get(node), locale)
      if (current !== next) node.nodeValue = next
      lastWritten.current.set(node, next)
    }

    const scan = target => {
      if (target.nodeType === Node.TEXT_NODE) {
        translateNode(target)
        return
      }
      if (target.nodeType !== Node.ELEMENT_NODE && target !== root) return
      const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT)
      let node
      while ((node = walker.nextNode())) translateNode(node)
    }

    scan(root)
    const observer = new MutationObserver(records => {
      for (const record of records) {
        if (record.type === 'characterData') translateNode(record.target)
        for (const added of record.addedNodes) scan(added)
      }
    })
    observer.observe(root, { subtree: true, childList: true, characterData: true })
    return () => observer.disconnect()
  }, [locale])

  return <div ref={rootRef} data-locale-page-content>{children}</div>
}
