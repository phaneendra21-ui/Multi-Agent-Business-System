import { ArrowRight, BookOpen, Leaf, LoaderCircle, ShoppingBasket, Sparkles } from 'lucide-react';
import { useState } from 'react';

type Sample = { slug: string; name: string; industry: string; description: string };
const icons = [ShoppingBasket, BookOpen, Leaf];
const example = 'An AI-powered learning platform for college students in India that provides personalised learning plans and affordable tutoring.';

export default function SampleGallery({
  items,
  onOpen,
  onQuick,
  loadingSlug = null,
}: {
  items: Sample[];
  onOpen: (slug: string) => void;
  onQuick: (idea: string) => void;
  loadingSlug?: string | null;
}) {
  const [idea, setIdea] = useState(example);
  const [ideaError, setIdeaError] = useState('');

  return (
    <section className="presentation-tools" aria-label="Sample analyses and quick intake">
      <div className="panel sample-gallery">
        <div className="panel-head">
          <div>
            <div className="eyebrow muted">PRESENTATION LIBRARY</div>
            <h3>Explore a completed sample</h3>
            <p>Open an illustrative analysis instantly. No external APIs are needed.</p>
          </div>
          <span className="mode-chip">DEMO DATA</span>
        </div>
        <div className="sample-tiles">
          {items.map((item, i) => {
            const Icon = icons[i % icons.length];
            const isLoading = loadingSlug === item.slug;
            return (
              <button
                type="button"
                className="sample-tile"
                key={item.slug}
                disabled={Boolean(loadingSlug)}
                onClick={() => onOpen(item.slug)}
              >
                <span className="sample-icon">
                  <Icon size={19} />
                </span>
                <span>
                  <b>{item.name}</b>
                  <small>{item.industry}</small>
                </span>
                {isLoading ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />}
              </button>
            );
          })}
        </div>
        {!items.length && <p className="subtle-note">Sample library is loading or the backend is unavailable.</p>}
      </div>
      <div className="panel quick-idea">
        <div className="eyebrow muted">
          <Sparkles size={14} /> QUICK INTAKE
        </div>
        <h3>Start with one idea</h3>
        <p>Edit the example or describe your own business.</p>
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            const trimmed = idea.trim();
            if (trimmed.length < 12) {
              setIdeaError('Please describe your idea in at least 12 characters.');
              return;
            }
            setIdeaError('');
            onQuick(trimmed);
          }}
        >
          <label className="sr-only" htmlFor="quick-idea">
            Business idea
          </label>
          <textarea
            id="quick-idea"
            value={idea}
            onChange={(e) => {
              setIdea(e.target.value);
              if (ideaError && e.target.value.trim().length >= 12) setIdeaError('');
            }}
            minLength={12}
            maxLength={10000}
            required
            rows={3}
          />
          {ideaError && (
            <small className="field-error" role="alert">
              {ideaError}
            </small>
          )}
          <button className="primary" type="submit">
            Continue to intake <ArrowRight size={15} />
          </button>
        </form>
      </div>
    </section>
  );
}
