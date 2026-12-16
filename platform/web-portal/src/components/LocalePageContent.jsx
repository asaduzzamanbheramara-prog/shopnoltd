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
  const attributeOriginals = useRef(new WeakMap())
  const attributeLastWritten = useRef(new WeakMap())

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
      const original = originals.current.get(node)
      const leading = original.match(/^\s*/u)?.[0] || ''
      const trailing = original.match(/\s*$/u)?.[0] || ''
      const core = original.slice(leading.length, original.length - trailing.length || undefined)
      if (!core) return
      const next = leading + translate(core, locale) + trailing
      if (current !== next) node.nodeValue = next
      lastWritten.current.set(node, next)
    }

    const translateAttributes = element => {
      // Honor the same opt-out boundary for attributes as for text nodes.
      if (element.closest(SKIP_TEXT)) return
      const names = ['placeholder', 'aria-label', 'title', 'alt']
      for (const name of names) {
        if (!element.hasAttribute(name)) continue
        let originalsForElement = attributeOriginals.current.get(element)
        if (!originalsForElement) { originalsForElement = new Map(); attributeOriginals.current.set(element, originalsForElement) }
        let lastForElement = attributeLastWritten.current.get(element)
        if (!lastForElement) { lastForElement = new Map(); attributeLastWritten.current.set(element, lastForElement) }
        const current = element.getAttribute(name)
        const last = lastForElement.get(name)
        if (!originalsForElement.has(name) || (last !== undefined && current !== last)) originalsForElement.set(name, current)
        const next = translate(originalsForElement.get(name), locale)
        if (current !== next) element.setAttribute(name, next)
        lastForElement.set(name, next)
      }
    }

    const scan = target => {
      if (target.nodeType === Node.TEXT_NODE) {
        translateNode(target)
        return
      }
      if (target.nodeType !== Node.ELEMENT_NODE && target !== root) return
      if (target.nodeType === Node.ELEMENT_NODE) translateAttributes(target)
      const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT, { acceptNode: node => node.parentElement?.closest(SKIP_TEXT) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT })
      let node
      while ((node = walker.nextNode())) translateNode(node)
      if (target.querySelectorAll) target.querySelectorAll('*').forEach(translateAttributes)
    }

    scan(root)
    const observer = new MutationObserver(records => {
      for (const record of records) {
        if (record.type === 'characterData') translateNode(record.target)
        if (record.type === 'attributes') translateAttributes(record.target)
        for (const added of record.addedNodes) scan(added)
      }
    })
    observer.observe(root, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['placeholder', 'aria-label', 'title', 'alt'] })
    return () => observer.disconnect()
  }, [locale])

  return <div ref={rootRef} data-locale-page-content>{children}</div>
}
