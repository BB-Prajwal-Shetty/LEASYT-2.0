import { MessageCircle } from 'lucide-react';
import './AIAssistantButton.css';

function AIAssistantButton() {
  const handleClick = () => {
    // AI functionality will be implemented later
  };

  return (
    <button
      className="ai-assistant-btn"
      onClick={handleClick}
      aria-label="Open AI Assistant"
    >
      <MessageCircle size={24} />
    </button>
  );
}

export default AIAssistantButton;
