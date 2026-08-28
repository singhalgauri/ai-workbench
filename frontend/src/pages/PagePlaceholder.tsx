type PagePlaceholderProps = {
  kicker: string
  title: string
  description: string
}

export function PagePlaceholder({
  kicker,
  title,
  description,
}: PagePlaceholderProps) {
  return (
    <>
      <p className="page-kicker">{kicker}</p>
      <h1 className="page-title">{title}</h1>
      <p className="page-description">{description}</p>
      <section className="placeholder-card" aria-label={`${title} workspace`}>
        {/* Page-specific workspace content will be added in the next slice. */}
      </section>
    </>
  )
}
