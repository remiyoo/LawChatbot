interface WelcomeScreenProps {
  suggestions: string[];
  disabled: boolean;
  onSuggestion: (question: string) => void;
}

export function WelcomeScreen({ suggestions, disabled, onSuggestion }: WelcomeScreenProps) {
  return (
    <section className="welcome" aria-labelledby="welcome-heading">
      <h1 id="welcome-heading">Bạn cần tra cứu quy định nào?</h1>
      <p className="welcome-copy">
        Hỏi bằng tiếng Việt. Mỗi câu trả lời kèm điều luật được trích dẫn.
      </p>
      {suggestions.length > 0 && (
        <>
          <p className="suggestion-heading">Bạn có thể bắt đầu với</p>
          <div className="suggestion-grid">
            {suggestions.slice(0, 4).map((suggestion, index) => (
              <button
                key={`${index}-${suggestion}`}
                type="button"
                className="suggestion-card"
                disabled={disabled}
                onClick={() => onSuggestion(suggestion)}
              >
                {suggestion}
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
