const API_URL = window.location.origin;

function App() {
  const [activeTab, setActiveTab] = React.useState('dashboard');
  const [stats, setStats] = React.useState(null);
  const [templates, setTemplates] = React.useState([]);
  const [containers, setContainers] = React.useState([]);
  const [backups, setBackups] = React.useState([]);
  const [loading, setLoading] = React.useState(false);
  const [selectedTemplates, setSelectedTemplates] = React.useState([]);
  const [selectedContainers, setSelectedContainers] = React.useState([]);
  const [selectedContainerRow, setSelectedContainerRow] = React.useState(null);
  const [selectedBackups, setSelectedBackups] = React.useState([]);
  const [selectedBackupRow, setSelectedBackupRow] = React.useState(null);
  const [templateSortBy, setTemplateSortBy] = React.useState('name');
  const [templateSortOrder, setTemplateSortOrder] = React.useState('asc');
  const [containerSortBy, setContainerSortBy] = React.useState('name');
  const [containerSortOrder, setContainerSortOrder] = React.useState('asc');
  const [backupSortBy, setBackupSortBy] = React.useState('name');
  const [backupSortOrder, setBackupSortOrder] = React.useState('desc');
  const [apiKey, setApiKey] = React.useState(localStorage.getItem('apiKey') || '');
  const [showApiKeyPrompt, setShowApiKeyPrompt] = React.useState(!localStorage.getItem('apiKey'));
  const [authRequired, setAuthRequired] = React.useState(true);
  const [deletedTemplates, setDeletedTemplates] = React.useState([]);
  const [dupPlan, setDupPlan] = React.useState(null);
  const [dupSelected, setDupSelected] = React.useState([]);
  const [selectedDeleted, setSelectedDeleted] = React.useState([]);
  const [plugins, setPlugins] = React.useState({ available: true, installed: [], removed: [], errors: [], leftovers: [], related: [], unknown: [] });
  const [deletedPlugins, setDeletedPlugins] = React.useState([]);
  const [selectedPlugins, setSelectedPlugins] = React.useState([]); // 'removed:<file>' or 'leftover:<folder>'
  const [searchTerm, setSearchTerm] = React.useState('');
  const [filterStatus, setFilterStatus] = React.useState('all'); // templates: all, matched, unmatched, ...
  const [containerFilter, setContainerFilter] = React.useState('all'); // containers: all, running, stopped
  const [sortBy, setSortBy] = React.useState('name'); // name, size, date
  const [editingTemplate, setEditingTemplate] = React.useState(null);
  const [editContent, setEditContent] = React.useState('');
  const [editorMode, setEditorMode] = React.useState('form'); // 'form' or 'xml'
  const [formData, setFormData] = React.useState({
    name: '',
    repository: '',
    tag: '',
    network: 'bridge',
    restart: 'unless-stopped',
    ports: [],
    volumes: [],
    environment: []
  });
  const [renamingTemplate, setRenamingTemplate] = React.useState(null);
  const [newTemplateName, setNewTemplateName] = React.useState('');
  const [theme, setTheme] = React.useState(localStorage.getItem('theme') || 'dark');
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const [selectedRow, setSelectedRow] = React.useState(null);
  const [version, setVersion] = React.useState(null);
  const [updateInfo, setUpdateInfo] = React.useState(null);
  const [checkingUpdates, setCheckingUpdates] = React.useState(false);

  // Apply theme on mount and change
  React.useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('theme', theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme(prev => prev === 'dark' ? 'light' : 'dark');
  };

  // API helper with authentication
  const fetchWithAuth = async (url, options = {}) => {
    const headers = {
      'X-API-Key': apiKey,
      'Content-Type': 'application/json',
          ...options.headers
    };

    const response = await fetch(url, { ...options, headers });

    if (response.status === 401) {
      setShowApiKeyPrompt(true);    
      localStorage.removeItem('apiKey');
          throw new Error('Unauthorized - Invalid API key');
    }

    return response;
  };    

  const handleApiKeySubmit = (e) => {
    e.preventDefault();
    const key = e.target.apikey.value.trim();
    if (key) {
      localStorage.setItem('apiKey', key);
      setApiKey(key);
      setShowApiKeyPrompt(false);
    }
  };

  const handleLogout = () => {
    if (window.confirm('Clear API key and logout?')) {
      localStorage.removeItem('apiKey');
      setApiKey('');
      setShowApiKeyPrompt(true);
    }
  };

  // Ask the server whether a login is needed (it can be disabled with DISABLE_AUTH=true)
  React.useEffect(() => {
    fetch(`${API_URL}/api/auth-status`)
      .then(r => r.json())
      .then(data => {
        if (data && data.auth_required === false) {
          setAuthRequired(false);
          setShowApiKeyPrompt(false);
        }
      })
      .catch(() => {});
  }, []);

  React.useEffect(() => {
    if ((apiKey || !authRequired) && !showApiKeyPrompt) {
      fetchStats();
      fetchTemplates();
      fetchContainers();
      fetchBackups();
      fetchDeleted();
      fetchPlugins();
    }
  }, [apiKey, showApiKeyPrompt, authRequired]);

  // Fetch version on mount
  React.useEffect(() => {
    fetchVersion();
  }, []);

  const fetchStats = async () => {
    try {
      const response = await fetchWithAuth(`${API_URL}/api/stats`);
      const data = await response.json();
      setStats(data);
    } catch (error) {
      console.error('Error fetching stats:', error);
    }
  };

  const fetchTemplates = async () => {
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/templates`);
      const data = await response.json();
      setTemplates(data);
    } catch (error) {
      console.error('Error fetching templates:', error);
    }
    setLoading(false);
  };

  const fetchContainers = async () => {
    try {
      const response = await fetchWithAuth(`${API_URL}/api/containers`);
      const data = await response.json();
      setContainers(data);
    } catch (error) {
      console.error('Error fetching containers:', error);
    }
  };

  const fetchBackups = async () => {
    try {
      const response = await fetchWithAuth(`${API_URL}/api/backups`);
      const data = await response.json();
      setBackups(data);
    } catch (error) {
      console.error('Error fetching backups:', error);
    }
  };

  const fetchPlugins = async () => {
    try {
      const [pr, dr] = await Promise.all([
        fetchWithAuth(`${API_URL}/api/plugins`),
        fetchWithAuth(`${API_URL}/api/deleted-plugins`)
      ]);
      const p = await pr.json();
      const d = await dr.json();
      if (p && Array.isArray(p.installed)) setPlugins(p);
      setDeletedPlugins(Array.isArray(d) ? d : []);
    } catch (error) {
      console.error('Error fetching plugins:', error);
    }
  };

  // Rows the Plugins tab can clean up. 'safe' = removed/failed plugin files and same-named leftovers;
  // 'review' = folders a removed plugin points at, or that nothing explains (must be checked by hand).
  const PLUGIN_NOTES = {
    removed: (r) => r.reinstalled ? 'Old copy: this plugin is installed again' : 'Install file of a plugin you uninstalled',
    error: () => 'Install file of a plugin that failed to install',
    leftover: (r) => `Folder of the removed plugin ${r.because}`,
    related: (r) => `Used by the removed plugin ${r.because} - may hold its settings, keys or backups`,
    unknown: () => 'No installed or removed plugin explains this folder'
  };
  const getPluginRows = (tier) => {
    const make = (kind, list) => list.map(r => ({
      key: `${kind}:${r.name}`, kind, name: r.name, tier: (kind === 'related' || kind === 'unknown') ? 'review' : 'safe',
      isFolder: !(kind === 'removed' || kind === 'error'), version: r.version || '',
      size: r.size, files: r.files, modified: r.modified, note: PLUGIN_NOTES[kind](r)
    }));
    const rows = [
      ...make('removed', plugins.removed), ...make('error', plugins.errors || []), ...make('leftover', plugins.leftovers),
      ...make('related', plugins.related || []), ...make('unknown', plugins.unknown || [])
    ].filter(r => !tier || r.tier === tier);
    const q = searchTerm.toLowerCase();
    return q ? rows.filter(r => r.name.toLowerCase().includes(q)) : rows;
  };

  const formatSize = (bytes) => bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${(bytes / 1024).toFixed(1)} KB`;

  const handleDeletePlugins = async () => {
    const chosen = getPluginRows().filter(r => selectedPlugins.includes(r.key));
    if (chosen.length === 0) {
      alert('Nothing selected');
      return;
    }
    const review = chosen.filter(r => r.tier === 'review');
    const lines = chosen.map(r => `  - ${r.name}${r.isFolder ? '/ (folder)' : ''}${r.tier === 'review' ? '   <-- CHECK FIRST' : ''}`).join('\n');
    if (!window.confirm(`Remove ${chosen.length} item${chosen.length === 1 ? '' : 's'} from the flash drive?\n\n${lines}\n\n` +
      `They are moved to your backups folder (deleted-plugins) and can be restored from this tab, but a plugin that is still using one may stop working until you do.`)) {
      return;
    }
    if (review.length > 0) {
      const typed = window.prompt(
        `${review.length} of these are NOT confirmed to be unused. They may hold settings, keys, passwords or backup data that an installed plugin or you still need (for example a backup tool's repository keys).\n\n` +
        `Only continue if you are sure. Type DELETE to confirm.`);
      if (typed !== 'DELETE') {
        return;
      }
    }
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/plugins/delete`, {
        method: 'POST',
        body: JSON.stringify({ items: chosen.map(r => ({ kind: r.kind, name: r.name })), confirmed_review: review.length > 0 })
      });
      const data = await response.json();
      if (response.ok) {
        alert(`Removed ${data.count} item(s)` + ((data.skipped || []).length ? `\nSkipped: ${data.skipped.map(s => `${s.name} (${s.reason})`).join(', ')}` : ''));
      } else {
        alert(data.error || 'Failed to remove');
      }
    } catch (error) {
      console.error('Error removing plugin files:', error);
      alert('Error removing plugin files');
    }
    setSelectedPlugins([]);
    await fetchPlugins();
    setLoading(false);
  };

  const handleRestorePlugins = async (ids) => {
    if (!ids.length) return;
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/deleted-plugins/restore`, {
        method: 'POST',
        body: JSON.stringify({ ids })
      });
      const data = await response.json();
      const skipped = (data.skipped || []).map(s => `${s.name || s.id}: ${s.reason}`);
      alert(response.ok ? `Restored ${data.count} item(s)` + (skipped.length ? `\nSkipped: ${skipped.join(', ')}` : '') : (data.error || 'Failed to restore'));
    } catch (error) {
      console.error('Error restoring plugin files:', error);
      alert('Error restoring plugin files');
    }
    await fetchPlugins();
    setLoading(false);
  };

  const fetchDeleted = async () => {
    try {
      const response = await fetchWithAuth(`${API_URL}/api/deleted-templates`);
      const data = await response.json();
      setDeletedTemplates(Array.isArray(data) ? data : []);
    } catch (error) {
      console.error('Error fetching deleted templates:', error);
    }
  };

  const restoreDeleted = async (ids) => {
    if (!ids.length) return;
    setLoading(true);
    try {
      const post = async (list, overwrite) => {
        const r = await fetchWithAuth(`${API_URL}/api/deleted-templates/restore`, {
          method: 'POST',
          body: JSON.stringify({ ids: list, overwrite })
        });
        return r.json();
      };
      let result = await post(ids, false);
      let restored = result.restored ? result.restored.length : 0;
      const exists = (result.skipped || []).filter(s => s.reason === 'exists');
      if (exists.length > 0 && window.confirm(
        `${exists.length} template(s) with the same name already exist:\n\n` +
        exists.slice(0, 10).map(s => s.filename).join('\n') +
        `\n\nOK = replace them with the restored copy (the current one is saved first).  Cancel = keep the current ones.`)) {
        const again = await post(exists.map(s => s.id), true);
        restored += again.restored ? again.restored.length : 0;
      }
      alert(`Restored ${restored} template(s)`);
    } catch (error) {
      console.error('Error restoring templates:', error);
      alert('Error restoring templates');
    }
    setSelectedDeleted([]);
    await fetchDeleted();
    fetchTemplates();
    fetchStats();
    setLoading(false);
  };

  // Newest deleted copy of each template that is not currently present
  const newestDeletedIds = () => {
    const seen = new Set();
    const ids = [];
    for (const d of deletedTemplates) {
      if (d.exists || seen.has(d.filename)) continue;
      seen.add(d.filename);
      ids.push(d.id);
    }
    return ids;
  };

  const fetchVersion = async () => {
    try {
      const response = await fetch(`${API_URL}/api/version`);
      const data = await response.json();
      setVersion(data);
    } catch (error) {
      console.error('Error fetching version:', error);
    }
  };

  const checkForUpdates = async () => {
    setCheckingUpdates(true);
    try {
      const response = await fetch(`${API_URL}/api/check-updates`);
      const data = await response.json();
      setUpdateInfo(data);
    } catch (error) {
      console.error('Error checking for updates:', error);
      setUpdateInfo({ error: 'Could not check for updates' });
    }
    setCheckingUpdates(false);
  };

  const handleDeleteTemplate = async (filename) => {
    if (!window.confirm(`Are you sure you want to delete ${filename}?`)) {
      return;
    }

    try {
      const response = await fetchWithAuth(`${API_URL}/api/templates/${filename}`, {
              method: 'DELETE'
      });

      if (response.ok) {
        alert('Template deleted successfully');      
        fetchTemplates();
        fetchStats();
        fetchDeleted();
      } else if (response.status === 409) {
        if (window.confirm(`${filename} is IN USE by a container. Delete it anyway? (a backup copy is kept)`)) {
          const forced = await fetchWithAuth(`${API_URL}/api/templates/${encodeURIComponent(filename)}?force=true`, { method: 'DELETE' });
          alert(forced.ok ? 'Template deleted successfully' : 'Error deleting template');
          fetchTemplates();
          fetchStats();
        }
      } else {
        alert('Error deleting template');
      }
    } catch (error) {
      console.error('Error deleting template:', error);
      alert('Error deleting template');
    }
  };

  const handleCloneTemplate = async (filename) => {
    const baseName = filename.replace('.xml', '');
    const defaultName = `${baseName}-copy`;
    
    const newName = prompt(`Clone "${filename}" as:`, defaultName);
    
    if (!newName) return; // Cancelled
    
    const trimmedName = newName.trim();
    if (!trimmedName) {    
      alert('Template name cannot be empty');
          return;
    }
    
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/templates/${filename}/clone`, {
        method: 'POST',
              body: JSON.stringify({ new_name: trimmedName })
      });

      const data = await response.json();

      if (response.ok) {
        alert(data.message || `Template cloned as ${data.filename}`);      
        fetchTemplates();
        fetchStats();
      } else {
        alert(data.error || 'Failed to clone template');
      }
    } catch (error) {
      console.error('Error cloning template:', error);
      alert('Error cloning template');
    }
    setLoading(false);
  };

  const handleViewTemplate = async (filename) => {
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/templates/${filename}`);
      const data = await response.json();

      if (response.ok) {
        console.log('Template content loaded:', data.content);
        setEditingTemplate(filename);      
        setEditContent(data.content);
        setEditorMode('form');
        
        // Parse XML to form data
        const parsedData = parseXmlToFormData(data.content);
        console.log('Parsed form data:', parsedData);
        
        // Set form data immediately and force re-render
        setFormData(parsedData);
        console.log('FormData state set with:', parsedData);
        
        // Force a re-render by updating the editor mode
        setTimeout(() => {
          setEditorMode('form');
        }, 100);
        
      } else {
        alert('Failed to load template');
      }
    } catch (error) {
      console.error('Error loading template:', error);
      alert('Error loading template');
    }
    setLoading(false);
  };

  // Parse XML content to form data
  const parseXmlToFormData = (xmlContent) => {
    try {
      console.log('Parsing XML content:', xmlContent);
      const parser = new DOMParser();
      const xmlDoc = parser.parseFromString(xmlContent, 'text/xml');
      
      // Check for XML parsing errors
      const parseError = xmlDoc.querySelector('parsererror');
      if (parseError) {
        console.error('XML parsing error:', parseError.textContent);
        return {};
      }
      
      console.log('XML document parsed successfully');
      
      const formData = {
        name: xmlDoc.querySelector('Name')?.textContent?.trim() || '',
        repository: xmlDoc.querySelector('Repository')?.textContent?.trim() || '',
        tag: xmlDoc.querySelector('Tag')?.textContent?.trim() || '',
        network: xmlDoc.querySelector('Network')?.textContent?.trim() || 'bridge',
        restart: xmlDoc.querySelector('RestartPolicy')?.textContent?.trim() || 'unless-stopped',
        ports: [],
        volumes: [],
        environment: []
      };
      
      console.log('Basic form data extracted:', formData);

      // Parse ports
      const portMappings = xmlDoc.querySelectorAll('Port');
      console.log('Found ports:', portMappings.length);
      portMappings.forEach(port => {
        const portData = {
          host: port.getAttribute('HostPort') || '',
          container: port.getAttribute('ContainerPort') || '',
          protocol: port.getAttribute('Protocol') || 'tcp'
        };
        console.log('Port data:', portData);
        formData.ports.push(portData);
      });

      // Parse volumes
      const volumeMappings = xmlDoc.querySelectorAll('Volume');
      console.log('Found volumes:', volumeMappings.length);
      volumeMappings.forEach(volume => {
        const volumeData = {
          host: volume.getAttribute('HostDir') || '',
          container: volume.getAttribute('ContainerDir') || '',
          mode: volume.getAttribute('Mode') || 'rw'
        };
        console.log('Volume data:', volumeData);
        formData.volumes.push(volumeData);
      });

      // Parse environment variables
      const envVars = xmlDoc.querySelectorAll('Environment');
      console.log('Found environment variables:', envVars.length);
      envVars.forEach(env => {
        const envData = {
          key: env.getAttribute('Name') || '',
          value: env.getAttribute('Value') || ''
        };
        console.log('Environment data:', envData);
        formData.environment.push(envData);
      });

      console.log('Final parsed form data:', formData);
      return formData;
    } catch (error) {
      console.error('Error parsing XML:', error);
      return {
        name: '',
        repository: '',
        tag: '',
        network: 'bridge',
        restart: 'unless-stopped',
        ports: [],
        volumes: [],
        environment: []
      };
    }
  };

  // Convert form data back to XML
  const formDataToXml = (formData) => {
    let xml = `<?xml version="1.0"?>
<Container version="2">
  <Name>${formData.name || ''}</Name>
  <Repository>${formData.repository || ''}</Repository>
  <Tag>${formData.tag || 'latest'}</Tag>
  <Network>${formData.network || 'bridge'}</Network>
  <RestartPolicy>${formData.restart || 'unless-stopped'}</RestartPolicy>`;

    // Add ports
    if (formData.ports && formData.ports.length > 0) {
      formData.ports.forEach(port => {
        if (port.host && port.container) {
          xml += `\n  <Port HostPort="${port.host}" ContainerPort="${port.container}" Protocol="${port.protocol || 'tcp'}"/>`;
        }
      });
    }

    // Add volumes
    if (formData.volumes && formData.volumes.length > 0) {
      formData.volumes.forEach(volume => {
        if (volume.host && volume.container) {
          xml += `\n  <Volume HostDir="${volume.host}" ContainerDir="${volume.container}" Mode="${volume.mode || 'rw'}"/>`;
        }
      });
    }

    // Add environment variables
    if (formData.environment && formData.environment.length > 0) {
      formData.environment.forEach(env => {
        if (env.key && env.value) {
          xml += `\n  <Environment Name="${env.key}" Value="${env.value}"/>`;
        }
      });
    }

    xml += '\n</Container>';
    return xml;
  };

  const handleSaveTemplate = async () => {
    if (!editingTemplate) return;

    setLoading(true);
    try {
      // Use form data or raw XML based on editor mode
      const content = editorMode === 'form' ? formDataToXml(formData) : editContent;
      
      const response = await fetchWithAuth(`${API_URL}/api/templates/${editingTemplate}/edit`, {
        method: 'PUT',
        body: JSON.stringify({ content: content })
      });

      const data = await response.json();

      if (response.ok) {
        alert(data.message || 'Template saved successfully');      
        setEditingTemplate(null);
        setEditContent('');
        setFormData({});
        setEditorMode('form');
        fetchTemplates();
      } else {
        alert(data.error || 'Failed to save template');
      }
    } catch (error) {
      console.error('Error saving template:', error);
      alert('Error saving template');
    }
    setLoading(false);
  };

  const handleCloseEditor = () => {
    if (editContent && window.confirm('You have unsaved changes. Close anyway?')) {
      setEditingTemplate(null);
      setEditContent('');
      setFormData({});
      setEditorMode('form');
    } else if (!editContent) {
      setEditingTemplate(null);
      setEditContent('');
      setFormData({});
      setEditorMode('form');
    }
  };

  // Form helper functions
  const addPort = () => {
    setFormData(prev => ({
      ...prev,
      ports: [...(prev.ports || []), { host: '', container: '', protocol: 'tcp' }]
    }));
  };

  const removePort = (index) => {
    setFormData(prev => ({
      ...prev,
      ports: prev.ports.filter((_, i) => i !== index)
    }));
  };

  const addVolume = () => {
    setFormData(prev => ({
      ...prev,
      volumes: [...(prev.volumes || []), { host: '', container: '', mode: 'rw' }]
    }));
  };

  const removeVolume = (index) => {
    setFormData(prev => ({
      ...prev,
      volumes: prev.volumes.filter((_, i) => i !== index)
    }));
  };

  const addEnvironment = () => {
    setFormData(prev => ({
      ...prev,
      environment: [...(prev.environment || []), { key: '', value: '' }]
    }));
  };

  const removeEnvironment = (index) => {
    setFormData(prev => ({
      ...prev,
      environment: prev.environment.filter((_, i) => i !== index)
    }));
  };

  // Container selection helpers
  const toggleContainerSelection = (containerId) => {
    setSelectedContainers(prev => 
      prev.includes(containerId) 
        ? prev.filter(id => id !== containerId)
        : [...prev, containerId]
    );
  };

  const handleBulkContainerAction = async (action) => {
    if (selectedContainers.length === 0) {
      alert('No containers selected');
      return;
    }

    if (!window.confirm(`Perform ${action} on ${selectedContainers.length} containers?`)) {
      return;
    }

    setLoading(true);
    for (const containerId of selectedContainers) {
      try {
        await handleContainerAction(containerId, action);
      } catch (error) {
        console.error(`Error ${action}ing container ${containerId}:`, error);
      }
    }
    setSelectedContainers([]);
    setLoading(false);
    alert(`Performed ${action} on ${selectedContainers.length} containers`);
  };

  // Remove the selected containers (the container only: images, appdata and templates are kept)
  const handleDeleteSelectedContainers = async () => {
    const chosen = containers.filter(c => selectedContainers.includes(c.id));
    if (chosen.length === 0) {
      alert('No containers selected');
      return;
    }
    const running = chosen.filter(c => c.state === 'running');
    const list = chosen.map(c => `  - ${c.name}${c.state === 'running' ? ' (running)' : ''}`).join('\n');
    const warn = running.length
      ? `\n\n${running.length} of them ${running.length === 1 ? 'is' : 'are'} running and will be stopped first.`
      : '';
    if (!window.confirm(`Permanently remove ${chosen.length} container${chosen.length === 1 ? '' : 's'}?\n\n${list}${warn}\n\nImages, appdata and templates are not touched. This cannot be undone.`)) {
      return;
    }

    setLoading(true);
    const failed = [];
    let removed = 0;
    for (const c of chosen) {
      try {
        const response = await fetchWithAuth(`${API_URL}/api/containers/${encodeURIComponent(c.name)}?force=${c.state === 'running'}`, {
          method: 'DELETE'
        });
        if (response.ok) {
          removed++;
        } else {
          const data = await response.json().catch(() => ({}));
          failed.push(`${c.name}: ${data.error || response.status}`);
        }
      } catch (error) {
        console.error(`Error removing container ${c.name}:`, error);
        failed.push(`${c.name}: request failed`);
      }
    }
    setSelectedContainers([]);
    await fetchContainers();
    setLoading(false);
    alert(`Removed ${removed} of ${chosen.length} containers.` + (failed.length ? `\n\nFailed:\n${failed.join('\n')}` : ''));
  };

  // Sorting helper functions
  const handleTemplateSort = (column) => {
    if (templateSortBy === column) {
      setTemplateSortOrder(templateSortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setTemplateSortBy(column);
      setTemplateSortOrder('asc');
    }
  };

  const handleContainerSort = (column) => {
    if (containerSortBy === column) {
      setContainerSortOrder(containerSortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setContainerSortBy(column);
      setContainerSortOrder('asc');
    }
  };

  const handleBackupSort = (column) => {
    if (backupSortBy === column) {
      setBackupSortOrder(backupSortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setBackupSortBy(column);
      setBackupSortOrder('desc'); // Default to newest first for backups
    }
  };

  const getSortIcon = (currentSortBy, sortBy, sortOrder) => {
    if (currentSortBy !== sortBy) return '↕️';
    return sortOrder === 'asc' ? '↑' : '↓';
  };

  const handleRenameTemplate = (filename) => {
    const baseName = filename.replace('.xml', '');
    setRenamingTemplate(filename);
    setNewTemplateName(baseName);
  };

  const handleSaveRename = async () => {
    if (!renamingTemplate || !newTemplateName.trim()) return;

    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/templates/${renamingTemplate}/rename`, {
        method: 'PATCH',
              body: JSON.stringify({ new_name: newTemplateName.trim() })
      });

      const data = await response.json();

      if (response.ok) {
        alert(data.message || 'Template renamed successfully');      
        setRenamingTemplate(null);
        setNewTemplateName('');
        fetchTemplates();
        fetchStats();
      } else {
        alert(data.error || 'Failed to rename template');
      }
    } catch (error) {
      console.error('Error renaming template:', error);
      alert('Error renaming template');
    }
    setLoading(false);
  };

  const handleContainerAction = async (containerName, action) => {
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/containers/${containerName}/${action}`, {
              method: 'POST'
      });

      const data = await response.json();

      if (response.ok) {
        alert(data.message || `Container ${action}ed successfully`);      
        fetchContainers();
      } else {
        alert(data.error || `Failed to ${action} container`);
      }
    } catch (error) {
      console.error(`Error ${action}ing container:`, error);
      alert(`Error ${action}ing container`);
    }
    setLoading(false);
  };

  const getPageTitle = () => {
    const titles = {
      'dashboard': 'Dashboard',
      'templates': `Templates (${getFilteredAndSortedTemplates().length}/${templates.length})`,
      'containers': `Containers (${containers.length})`,
      'backups': `Backups (${backups.length})`,
      'deleted': `Deleted templates (${deletedTemplates.length})`,
      'plugins': `Plugins (${getPluginRows().length} listed)`
    };
    return titles[activeTab] || 'Dashboard';
  };

  const handleCleanupTemplates = async (dryRun = true) => {
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/templates/cleanup`, {
        method: 'POST',
              body: JSON.stringify({ dry_run: dryRun })
      });

      const data = await response.json();

      if (dryRun) {
        const unusedCount = data.unused_templates.length;      
        if (unusedCount > 0) {
          if (window.confirm(`Found ${unusedCount} unused templates. Delete them?`)) {
            handleCleanupTemplates(false);
          }
        } else {
          alert('No unused templates found!');
        }
      } else {
        alert(`Deleted ${data.count} unused templates`);
        fetchTemplates();
        fetchStats();
      }
    } catch (error) {
      console.error('Error cleaning up templates:', error);
      alert('Error cleaning up templates');
    }
    setLoading(false);
  };

  const handleFixNames = async () => {
    setLoading(true);
    try {
      const call = async (dryRun) => {
        const r = await fetchWithAuth(`${API_URL}/api/templates/fix-names`, {
          method: 'POST',
          body: JSON.stringify({ dry_run: dryRun })
        });
        return r.json();
      };
      const plan = await call(true);
      if (!plan.renames || plan.renames.length === 0) {
        alert(plan.skipped && plan.skipped.length
          ? `Nothing can be renamed: ${plan.skipped.length} template(s) would collide with an existing name.`
          : 'All template names are already correct.');
      } else {
        const preview = plan.renames.slice(0, 12).map(r => `${r.from}  →  ${r.to}`).join('\n') +
          (plan.renames.length > 12 ? `\n... and ${plan.renames.length - 12} more` : '');
        const note = plan.skipped.length ? `\n\n${plan.skipped.length} will be skipped because the proper name already exists.` : '';
        if (window.confirm(`Rename ${plan.renames.length} template(s) to my-<Name>.xml?\n\n${preview}${note}`)) {
          const result = await call(false);
          alert(`Renamed ${result.count} template(s)`);
        }
      }
    } catch (error) {
      console.error('Error fixing template names:', error);
      alert('Error renaming templates');
    }
    fetchTemplates();
    fetchStats();
    setLoading(false);
  };

  // Step 1: look for duplicates and show them (with a diff) for review
  const handleRemoveDuplicates = async () => {
    setLoading(true);
    try {
      const r = await fetchWithAuth(`${API_URL}/api/templates/duplicates`, {
        method: 'POST',
        body: JSON.stringify({ dry_run: true })
      });
      const plan = await r.json();
      if (!plan.duplicates || plan.duplicates.length === 0) {
        alert('No duplicate templates found.');
      } else {
        setDupPlan(plan.duplicates);
        setDupSelected(plan.duplicates.map(d => d.filename));
      }
    } catch (error) {
      console.error('Error looking for duplicates:', error);
      alert('Error looking for duplicates');
    }
    setLoading(false);
  };

  // Step 2: remove the ones that were checked in the review window
  const confirmRemoveDuplicates = async () => {
    setLoading(true);
    try {
      const r = await fetchWithAuth(`${API_URL}/api/templates/duplicates`, {
        method: 'POST',
        body: JSON.stringify({ dry_run: false, filenames: dupSelected })
      });
      const result = await r.json();
      alert(`Removed ${result.count} duplicate template(s). They are in the Deleted tab if you need them back.`);
    } catch (error) {
      console.error('Error removing duplicates:', error);
      alert('Error removing duplicates');
    }
    setDupPlan(null);
    setDupSelected([]);
    fetchTemplates();
    fetchStats();
    fetchDeleted();
    setLoading(false);
  };

  const handleCreateBackup = async () => {
    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/backups`, {
        method: 'POST',
              body: JSON.stringify({})
      });

      const data = await response.json();
      if (data.success) {      
        alert(`Backup created: ${data.backup_name}`);
        fetchBackups();
      }
    } catch (error) {
      console.error('Error creating backup:', error);
      alert('Error creating backup');
    }
    setLoading(false);
  };

  const handleDeleteBackup = async (backupName) => {
    if (!window.confirm(`Delete backup ${backupName}?`)) {
      return;
    }

    try {
      const response = await fetchWithAuth(`${API_URL}/api/backups/${backupName}`, {
              method: 'DELETE'
      });

      if (response.ok) {
        alert('Backup deleted');      
        fetchBackups();
      }
    } catch (error) {
      console.error('Error deleting backup:', error);
      alert('Error deleting backup');
    }
  };

  const toggleBackupSelection = (backupName) => {
    setSelectedBackups(prev => 
      prev.includes(backupName) 
        ? prev.filter(name => name !== backupName)
        : [...prev, backupName]
    );
  };

  const handleBulkBackupAction = async (action) => {
    if (selectedBackups.length === 0) {
      alert('No backups selected');
      return;
    }

    if (action === 'delete') {
      if (!window.confirm(`Delete ${selectedBackups.length} selected backups?`)) {
        return;
      }
    }
    
    setLoading(true);
    try {
      const promises = selectedBackups.map(backupName => {
        if (action === 'delete') {
          return fetchWithAuth(`${API_URL}/api/backups/${backupName}`, {
            method: 'DELETE'
          });
        }
        return Promise.resolve();
      });
      
      await Promise.all(promises);
      setSelectedBackups([]);
      fetchBackups();
    } catch (error) {
      console.error(`Error ${action}ing backups:`, error);
      alert(`Error ${action}ing backups`);
    }
    setLoading(false);
  };

  const handleRestoreBackup = async (backupName) => {
    if (!window.confirm(`Restore templates from backup ${backupName}? This will copy all templates from the backup to your templates directory. Existing templates with the same name will be overwritten.`)) {
      return;
    }

    setLoading(true);
    try {
      const response = await fetchWithAuth(`${API_URL}/api/backups/${backupName}/restore`, {
              method: 'POST'
      });

      const data = await response.json();

      if (response.ok) {
        alert(data.message || 'Backup restored successfully');      
        fetchTemplates();
        fetchStats();
      } else {
        alert(data.error || 'Error restoring backup');
      }
    } catch (error) {
      console.error('Error restoring backup:', error);
      alert('Error restoring backup');
    }
    setLoading(false);
  };

  const formatBytes = (bytes) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  };

  const formatDate = (isoString) => {
    return new Date(isoString).toLocaleString();
  };

  // Simple SVG Pie Chart Component
  const PieChart = ({ matched, unmatched }) => {
    const total = matched + unmatched;
    if (total === 0) return null;
    
    const matchedPercent = (matched / total) * 100;
    const unmatchedPercent = (unmatched / total) * 100;
    
    // Calculate pie chart segments
    const matchedAngle = (matched / total) * 360;
    const unmatchedAngle = (unmatched / total) * 360;
    
    const getCoordinatesForPercent = (percent) => {
      const x = Math.cos(2 * Math.PI * percent);
      const y = Math.sin(2 * Math.PI * percent);
      return [x, y];
    };
    
    const matchedPath = () => {
      const [startX, startY] = getCoordinatesForPercent(0);
      const [endX, endY] = getCoordinatesForPercent(matched / total);
      const largeArcFlag = matched / total > 0.5 ? 1 : 0;
      
      return [
        `M 0 0`,
        `L ${startX} ${startY}`,
        `A 1 1 0 ${largeArcFlag} 1 ${endX} ${endY}`,
        `Z`
      ].join(' ');
    };
    
    const unmatchedPath = () => {
      const [startX, startY] = getCoordinatesForPercent(matched / total);
      const [endX, endY] = getCoordinatesForPercent(1);
      const largeArcFlag = unmatched / total > 0.5 ? 1 : 0;
      
      return [
        `M 0 0`,
        `L ${startX} ${startY}`,
        `A 1 1 0 ${largeArcFlag} 1 ${endX} ${endY}`,
        `Z`
      ].join(' ');
    };
    
    return React.createElement('div', { className: 'pie-chart-container' },
      React.createElement('svg', { viewBox: '-1 -1 2 2', className: 'pie-chart' },
        React.createElement('path', {
          d: matchedPath(),
          fill: '#5cb85c',
          stroke: '#1b1b1b',
          strokeWidth: '0.02'
        }),
        React.createElement('path', {
          d: unmatchedPath(),
          fill: '#f0ad4e',
          stroke: '#1b1b1b',
          strokeWidth: '0.02'
        })
      ),
      React.createElement('div', { className: 'chart-legend' },
        React.createElement('div', { className: 'legend-item' },
          React.createElement('span', { className: 'legend-color', style: { background: '#5cb85c' } }),
          React.createElement('span', null, `Matched: ${matched} (${matchedPercent.toFixed(1)}%)`)
        ),
        React.createElement('div', { className: 'legend-item' },
          React.createElement('span', { className: 'legend-color', style: { background: '#f0ad4e' } }),
          React.createElement('span', null, `Unused: ${unmatched} (${unmatchedPercent.toFixed(1)}%)`)
        )
      )
    );
  };

  const toggleTemplateSelection = (filename) => {
    setSelectedTemplates(prev => 
      prev.includes(filename) 
        ? prev.filter(f => f !== filename)
        : [...prev, filename]
    );
  };

  const handleDeleteSelected = async () => {
    if (selectedTemplates.length === 0) {
      alert('No templates selected');
      return;
    }

    const chosen = templates.filter(t => selectedTemplates.includes(t.filename));
    const inUse = chosen.filter(t => t.matched);
    const preview = chosen.slice(0, 10).map(t => t.filename).join('\n') + (chosen.length > 10 ? `\n... and ${chosen.length - 10} more` : '');

    if (!window.confirm(`Delete these ${chosen.length} templates? (a backup copy is kept)\n\n${preview}`)) {
      return;
    }

    // Templates that belong to existing containers are skipped unless explicitly confirmed
    let includeInUse = false;
    if (inUse.length > 0) {
      includeInUse = window.confirm(
        `WARNING: ${inUse.length} of the selected templates are IN USE by containers:\n\n` +
        inUse.slice(0, 10).map(t => t.filename).join('\n') +
        `\n\nOK = delete them too.  Cancel = skip them and delete only the unused ones.`);
    }

    setLoading(true);
    let deleted = 0;
    for (const t of chosen) {
      if (t.matched && !includeInUse) continue;
      try {
        const url = `${API_URL}/api/templates/${encodeURIComponent(t.filename)}` + (t.matched ? '?force=true' : '');
        const r = await fetchWithAuth(url, { method: 'DELETE' });
        if (r.ok) deleted++;
      } catch (error) {
        console.error(`Error deleting ${t.filename}:`, error);
      }
    }
    setSelectedTemplates([]);
    fetchTemplates();
    fetchStats();
    fetchDeleted();
    setLoading(false);
    alert(`Deleted ${deleted} of ${chosen.length} selected templates`);
  };

  // Filter and sort templates
  const getFilteredAndSortedTemplates = () => {
    let filtered = templates;

    // Apply search filter
    if (searchTerm) {
      filtered = filtered.filter(t => 
        t.filename.toLowerCase().includes(searchTerm.toLowerCase()) ||
        (t.container && t.container.name.toLowerCase().includes(searchTerm.toLowerCase()))
      );
    }

    // Apply status filter
    if (filterStatus === 'matched') {
      filtered = filtered.filter(t => t.matched);
    } else if (filterStatus === 'unmatched') {
      filtered = filtered.filter(t => !t.matched);
    } else if (filterStatus === 'rename') {
      filtered = filtered.filter(t => t.needs_rename);
    } else if (filterStatus === 'duplicate') {
      filtered = filtered.filter(t => t.duplicate_of);
    }

    // Apply sorting
    filtered.sort((a, b) => {
      let result = 0;
      if (templateSortBy === 'name') {
        result = a.filename.localeCompare(b.filename);
      } else if (templateSortBy === 'size') {
        result = b.size - a.size;
      } else if (templateSortBy === 'date') {
        result = new Date(b.modified) - new Date(a.modified);
      }
      return templateSortOrder === 'desc' ? -result : result;
    });

    return filtered;
  };

  // Filter and sort containers
  const getFilteredAndSortedContainers = () => {
    let filtered = containers;

    // Apply search filter
    if (searchTerm) {
      const q = searchTerm.toLowerCase();
      filtered = filtered.filter(c =>
        (c.name || '').toLowerCase().includes(q) || (c.image || '').toLowerCase().includes(q));
    }

    // Apply running/stopped filter (anything that is not running counts as stopped)
    if (containerFilter === 'running') {
      filtered = filtered.filter(c => c.state === 'running');
    } else if (containerFilter === 'stopped') {
      filtered = filtered.filter(c => c.state !== 'running');
    }

    // Sort a copy so the stored list is never reordered in place
    filtered = [...filtered];
    filtered.sort((a, b) => {
      let result = 0;
      if (containerSortBy === 'name') {
        result = a.name.localeCompare(b.name);
      } else if (containerSortBy === 'image') {
        result = a.image.localeCompare(b.image);
      } else if (containerSortBy === 'state') {
        result = a.state.localeCompare(b.state);
      }
      return containerSortOrder === 'desc' ? -result : result;
    });

    return filtered;
  };

  // Filter and sort backups
  const getFilteredAndSortedBackups = () => {
    let filtered = backups;

    // Apply sorting
    filtered.sort((a, b) => {
      let result = 0;
      if (backupSortBy === 'name') {
        result = a.name.localeCompare(b.name);
      } else if (backupSortBy === 'size') {
        result = b.size - a.size;
      } else if (backupSortBy === 'date') {
        result = new Date(b.created) - new Date(a.created);
      } else if (backupSortBy === 'containers') {
        result = (b.container_count || 0) - (a.container_count || 0);
      } else if (backupSortBy === 'templates') {
        result = (b.template_count || 0) - (a.template_count || 0);
      }
      return backupSortOrder === 'desc' ? -result : result;
    });

    return filtered;
  };

  return React.createElement('div', { className: 'app-container' },
    // API Key Prompt Modal
    showApiKeyPrompt && React.createElement('div', { className: 'modal-overlay' },
      React.createElement('div', { className: 'modal' },
        React.createElement('h2', null, '🔑 API Key Required'),
        React.createElement('p', null, 'Enter your API key to access Template Janitor.'),
        React.createElement('p', { className: 'text-small text-muted' }, 
          'First start: find the key in the container log (Docker tab → Container icon → Logs). It is also saved in appdata/template-janitor/config/api_key.'),
        React.createElement('form', { onSubmit: handleApiKeySubmit },
          React.createElement('input', {
            type: 'password',
            name: 'apikey',
            placeholder: 'Enter API key',
            autoFocus: true,
            required: true,
            style: { width: '100%', padding: '10px', marginBottom: '10px', fontSize: '14px' }
          }),
          React.createElement('button', { type: 'submit', className: 'btn btn-primary' }, 'Submit')
        )
      )
    ),
    // Template Editor Modal
    editingTemplate && React.createElement('div', { className: 'modal-overlay' },
      React.createElement('div', { className: 'modal modal-large' },
        React.createElement('div', { className: 'modal-header' },
          React.createElement('div', { className: 'modal-header-left' },
            React.createElement('h2', null, `✏️ Edit: ${editingTemplate}`)
          ),
          React.createElement('div', { className: 'modal-header-center' },
            React.createElement('div', { className: 'editor-mode-toggle' },
              React.createElement('button', {
                className: `mode-button ${editorMode === 'form' ? 'active' : ''}`,
                onClick: () => setEditorMode('form')
              }, 'Form Editor'),
              React.createElement('button', {
                className: `mode-button ${editorMode === 'xml' ? 'active' : ''}`,
                onClick: () => setEditorMode('xml')
              }, 'Raw XML')
            )
          ),
          React.createElement('div', { className: 'modal-header-right' },
            React.createElement('button', {
              className: 'close-button',
              onClick: handleCloseEditor
          }, '✕')
          )
        ),
        React.createElement('div', { className: 'modal-body' },
          editorMode === 'form' ? 
            // Form-based editor
            React.createElement('div', { 
              className: 'form-editor',
              key: `form-${editingTemplate}`
            },
              // Debug: Log formData when form is rendered
              console.log('FormData when rendering form:', formData),
              // Basic Information
              React.createElement('div', { className: 'form-section' },
                React.createElement('h3', null, 'Basic Information'),
                React.createElement('div', { className: 'form-row' },
                  React.createElement('div', { className: 'form-group' },
                    React.createElement('label', null, 'Container Name'),
                    React.createElement('input', {
                      type: 'text',
                      value: formData.name || '',
                      onChange: (e) => {
                        console.log('Name field changed:', e.target.value);
                        setFormData(prev => ({ ...prev, name: e.target.value }));
                      },
                      placeholder: 'my-container',
                      className: 'form-input'
                    })
                  ),
                  React.createElement('div', { className: 'form-group' },
                    React.createElement('label', null, 'Repository'),
                    React.createElement('input', {
                      type: 'text',
                      value: formData.repository || '',
                      onChange: (e) => setFormData(prev => ({ ...prev, repository: e.target.value })),
                      placeholder: 'nginx',
                      className: 'form-input'
                    })
                  )
                ),
                React.createElement('div', { className: 'form-row' },
                  React.createElement('div', { className: 'form-group' },
                    React.createElement('label', null, 'Tag'),
                    React.createElement('input', {
                      type: 'text',
                      value: formData.tag || '',
                      onChange: (e) => setFormData(prev => ({ ...prev, tag: e.target.value })),
                      placeholder: 'latest'
                    })
                  ),
                  React.createElement('div', { className: 'form-group' },
                    React.createElement('label', null, 'Network'),
                    React.createElement('select', {
                      value: formData.network || 'bridge',
                      onChange: (e) => setFormData(prev => ({ ...prev, network: e.target.value }))
                    },
                      React.createElement('option', { value: 'bridge' }, 'Bridge'),
                      React.createElement('option', { value: 'host' }, 'Host'),
                      React.createElement('option', { value: 'none' }, 'None')
                    )
                  )
                ),
                React.createElement('div', { className: 'form-row' },
                  React.createElement('div', { className: 'form-group' },
                    React.createElement('label', null, 'Restart Policy'),
                    React.createElement('select', {
                      value: formData.restart || 'unless-stopped',
                      onChange: (e) => setFormData(prev => ({ ...prev, restart: e.target.value }))
                    },
                      React.createElement('option', { value: 'no' }, 'No'),
                      React.createElement('option', { value: 'always' }, 'Always'),
                      React.createElement('option', { value: 'unless-stopped' }, 'Unless Stopped'),
                      React.createElement('option', { value: 'on-failure' }, 'On Failure')
                    )
                  )
                )
              ),
              // Port Mappings
              React.createElement('div', { className: 'form-section' },
                React.createElement('div', { className: 'section-header' },
                  React.createElement('h3', null, 'Port Mappings'),
                  React.createElement('button', { 
                    type: 'button', 
                    className: 'btn btn-secondary btn-small',
                    onClick: addPort
                  }, '+ Add Port')
                ),
                React.createElement('div', { className: 'ports-list' },
                  (formData.ports || []).map((port, index) => React.createElement('div', { key: index, className: 'port-item' },
                    React.createElement('input', {
                      type: 'text',
                      placeholder: 'Host Port',
                      value: port.host,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        ports: prev.ports.map((p, i) => i === index ? { ...p, host: e.target.value } : p)
                      }))
                    }),
                    React.createElement('span', null, ':'),
                    React.createElement('input', {
                      type: 'text',
                      placeholder: 'Container Port',
                      value: port.container,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        ports: prev.ports.map((p, i) => i === index ? { ...p, container: e.target.value } : p)
                      }))
                    }),
                    React.createElement('select', {
                      value: port.protocol,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        ports: prev.ports.map((p, i) => i === index ? { ...p, protocol: e.target.value } : p)
                      }))
                    },
                      React.createElement('option', { value: 'tcp' }, 'TCP'),
                      React.createElement('option', { value: 'udp' }, 'UDP')
                    ),
                    React.createElement('button', {
                      type: 'button',
                      className: 'btn btn-danger btn-small',
                      onClick: () => removePort(index)
                    }, '×')
                  ))
                )
              ),
              // Volume Mappings
              React.createElement('div', { className: 'form-section' },
                React.createElement('div', { className: 'section-header' },
                  React.createElement('h3', null, 'Volume Mappings'),
                  React.createElement('button', { 
                    type: 'button', 
                    className: 'btn btn-secondary btn-small',
                    onClick: addVolume
                  }, '+ Add Volume')
                ),
                React.createElement('div', { className: 'volumes-list' },
                  (formData.volumes || []).map((volume, index) => React.createElement('div', { key: index, className: 'volume-item' },
                    React.createElement('input', {
                      type: 'text',
                      placeholder: 'Host Directory',
                      value: volume.host,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        volumes: prev.volumes.map((v, i) => i === index ? { ...v, host: e.target.value } : v)
                      }))
                    }),
                    React.createElement('span', null, ':'),
                    React.createElement('input', {
                      type: 'text',
                      placeholder: 'Container Directory',
                      value: volume.container,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        volumes: prev.volumes.map((v, i) => i === index ? { ...v, container: e.target.value } : v)
                      }))
                    }),
                    React.createElement('select', {
                      value: volume.mode,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        volumes: prev.volumes.map((v, i) => i === index ? { ...v, mode: e.target.value } : v)
                      }))
                    },
                      React.createElement('option', { value: 'rw' }, 'Read/Write'),
                      React.createElement('option', { value: 'ro' }, 'Read Only')
                    ),
                    React.createElement('button', {
                      type: 'button',
                      className: 'btn btn-danger btn-small',
                      onClick: () => removeVolume(index)
                    }, '×')
                  ))
                )
              ),
              // Environment Variables
              React.createElement('div', { className: 'form-section' },
                React.createElement('div', { className: 'section-header' },
                  React.createElement('h3', null, 'Environment Variables'),
                  React.createElement('button', { 
                    type: 'button', 
                    className: 'btn btn-secondary btn-small',
                    onClick: addEnvironment
                  }, '+ Add Variable')
                ),
                React.createElement('div', { className: 'environment-list' },
                  (formData.environment || []).map((env, index) => React.createElement('div', { key: index, className: 'env-item' },
                    React.createElement('input', {
                      type: 'text',
                      placeholder: 'Variable Name',
                      value: env.key,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        environment: prev.environment.map((env, i) => i === index ? { ...env, key: e.target.value } : env)
                      }))
                    }),
                    React.createElement('span', null, '='),
                    React.createElement('input', {
                      type: 'text',
                      placeholder: 'Value',
                      value: env.value,
                      onChange: (e) => setFormData(prev => ({
                        ...prev,
                        environment: prev.environment.map((env, i) => i === index ? { ...env, value: e.target.value } : env)
                      }))
                    }),
                    React.createElement('button', {
                      type: 'button',
                      className: 'btn btn-danger btn-small',
                      onClick: () => removeEnvironment(index)
                    }, '×')
                  ))
                )
              )
            ) :
            // Raw XML editor
            React.createElement('textarea', {
              className: 'code-editor',
              value: editContent,
              onChange: (e) => setEditContent(e.target.value),
              spellCheck: false,
              rows: 20
            })
        ),
        React.createElement('div', { className: 'modal-footer' },
          React.createElement('button', {
            className: 'btn btn-secondary',
            onClick: handleCloseEditor
          }, 'Cancel'),
          React.createElement('button', {
            className: 'btn btn-primary',
            onClick: handleSaveTemplate,
            disabled: loading
          }, loading ? 'Saving...' : 'Save Changes')
        )
      )
    ),
    // Rename Template Modal
    dupPlan && React.createElement('div', { className: 'modal-overlay' },
      React.createElement('div', { className: 'modal modal-large' },
        React.createElement('div', { className: 'modal-header' },
          React.createElement('h2', null, `Duplicate templates (${dupPlan.length})`)
        ),
        React.createElement('div', { className: 'modal-body' },
          React.createElement('p', null, 'Checked files will be removed; the file named under "keeping" stays. Removed files are saved in the Deleted tab and can be restored. In a diff, ',
            React.createElement('span', { className: 'diff-del' }, '- lines'), ' are only in the file you keep and ',
            React.createElement('span', { className: 'diff-add' }, '+ lines'), ' are only in the duplicate.'),
          dupPlan.map(d => React.createElement('div', { key: d.filename, className: 'dup-item' },
            React.createElement('label', { className: 'dup-head' },
              React.createElement('input', {
                type: 'checkbox',
                checked: dupSelected.includes(d.filename),
                onChange: () => setDupSelected(prev => prev.includes(d.filename) ? prev.filter(f => f !== d.filename) : [...prev, d.filename])
              }),
              React.createElement('span', { className: 'dup-names' },
                React.createElement('strong', null, d.filename),
                React.createElement('span', { className: 'dup-keep' }, ` → keeping ${d.keep}`)),
              d.identical
                ? React.createElement('span', { className: 'status-badge status-matched' }, 'Identical')
                : React.createElement('span', { className: 'status-badge status-unused' }, d.duplicate_is_newer ? 'Differs (duplicate is newer)' : 'Differs')
            ),
            !d.identical && d.diff && d.diff.length > 0 && React.createElement('details', null,
              React.createElement('summary', null, 'Show differences'),
              React.createElement('pre', { className: 'diff-view' },
                d.diff.map((line, i) => React.createElement('div', {
                  key: i,
                  className: line.startsWith('+++') || line.startsWith('---') ? 'diff-file'
                    : line.startsWith('+') ? 'diff-add'
                    : line.startsWith('-') ? 'diff-del'
                    : line.startsWith('@@') ? 'diff-hunk' : ''
                }, line || ' ')))
            )
          ))
        ),
        React.createElement('div', { className: 'modal-footer' },
          React.createElement('button', {
            className: 'btn btn-secondary',
            onClick: () => { setDupPlan(null); setDupSelected([]); }
          }, 'Cancel'),
          React.createElement('button', {
            className: 'btn btn-danger',
            onClick: confirmRemoveDuplicates,
            disabled: loading || dupSelected.length === 0
          }, loading ? 'Removing...' : `Remove ${dupSelected.length} duplicate(s)`)
        )
      )
    ),
    renamingTemplate && React.createElement('div', { className: 'modal-overlay' },
      React.createElement('div', { className: 'modal' },
        React.createElement('h2', null, '✏️ Rename Template'),
        React.createElement('p', null, `Renaming: ${renamingTemplate}`),
        React.createElement('div', { style: { marginBottom: '15px' } },
          React.createElement('label', { style: { display: 'block', marginBottom: '5px', color: 'var(--unraid-text-secondary)' } }, 'New name:'),
          React.createElement('input', {
            type: 'text',
            value: newTemplateName,
            onChange: (e) => setNewTemplateName(e.target.value),
            placeholder: 'template-name',
            style: { width: '100%', padding: '10px', fontSize: '14px' },
            autoFocus: true
          })
        ),
        React.createElement('div', { className: 'modal-footer' },
          React.createElement('button', {
            className: 'btn btn-secondary',
            onClick: () => {
              setRenamingTemplate(null);
              setNewTemplateName('');
            }
          }, 'Cancel'),
          React.createElement('button', {
            className: 'btn btn-primary',
            onClick: handleSaveRename,
            disabled: loading || !newTemplateName.trim()
          }, loading ? 'Renaming...' : 'Rename')
        )
      )
    ),
    // Sidebar Navigation
    !showApiKeyPrompt && React.createElement('aside', { 
      className: `sidebar ${mobileMenuOpen ? 'mobile-open' : ''}`
    },
      // Sidebar Header
      React.createElement('div', { className: 'sidebar-header' },
        React.createElement('div', { className: 'sidebar-logo' },
          React.createElement('img', {
            src: '/static/png/logo.svg',
            alt: 'Template Janitor logo',
            className: 'logo'
          })
        ),
        React.createElement('div', { className: 'sidebar-brand' },
          React.createElement('strong', null, 'Template Janitor'),
          React.createElement('span', null, 'Unraid fork')
        )
      ),
      // Sidebar Navigation
      React.createElement('nav', { className: 'sidebar-nav' },
        React.createElement('div', {
          className: `nav-item ${activeTab === 'dashboard' ? 'active' : ''}`,
          onClick: () => { setActiveTab('dashboard'); setMobileMenuOpen(false); }
        },
          React.createElement('i', { className: 'lni lni-dashboard nav-icon' }),
          React.createElement('span', null, 'Dashboard')
        ),
        React.createElement('div', {
          className: `nav-item ${activeTab === 'templates' ? 'active' : ''}`,
          onClick: () => { setActiveTab('templates'); setMobileMenuOpen(false); }
        },
          React.createElement('i', { className: 'lni lni-files nav-icon' }),
          React.createElement('span', null, 'Templates')
        ),
        React.createElement('div', {
          className: `nav-item ${activeTab === 'containers' ? 'active' : ''}`,
          onClick: () => { setActiveTab('containers'); setMobileMenuOpen(false); }
        },
          React.createElement('i', { className: 'lni lni-docker nav-icon' }),
          React.createElement('span', null, 'Containers')
        ),
        React.createElement('div', {
          className: `nav-item ${activeTab === 'backups' ? 'active' : ''}`,
          onClick: () => { setActiveTab('backups'); setMobileMenuOpen(false); }
        },
          React.createElement('i', { className: 'lni lni-cloud-upload nav-icon' }),
          React.createElement('span', null, 'Backups')
        ),
        React.createElement('div', {
          className: `nav-item ${activeTab === 'plugins' ? 'active' : ''}`,
          onClick: () => { setActiveTab('plugins'); fetchPlugins(); setMobileMenuOpen(false); }
        },
          React.createElement('i', { className: 'lni lni-package nav-icon' }),
          React.createElement('span', null, 'Plugins')
        ),
        React.createElement('div', {
          className: `nav-item ${activeTab === 'deleted' ? 'active' : ''}`,
          onClick: () => { setActiveTab('deleted'); fetchDeleted(); setMobileMenuOpen(false); }
        },
          React.createElement('i', { className: 'lni lni-trash-can nav-icon' }),
          React.createElement('span', null, 'Deleted')
        )
      ),
      // Sidebar Footer
      React.createElement('div', { className: 'sidebar-footer' },
        React.createElement('div', { className: 'theme-toggle', onClick: toggleTheme },
          React.createElement('span', { className: 'theme-label' },
            React.createElement('i', { className: `lni ${theme === 'dark' ? 'lni-moon' : 'lni-sun'}` }),
            React.createElement('span', null, theme === 'dark' ? 'Dark' : 'Light')
          ),
          React.createElement('div', { className: `theme-switch ${theme === 'dark' ? 'active' : ''}` },
            React.createElement('div', { className: 'theme-switch-thumb' })
          )
        ),
        authRequired && React.createElement('button', {
          onClick: handleLogout,
          style: { 
            width: '100%', 
            marginTop: '10px', 
            padding: '10px', 
            background: 'var(--unraid-bg-tertiary)',
            border: '1px solid var(--unraid-border)',
            borderRadius: '6px',
            color: 'var(--unraid-text-secondary)',
            cursor: 'pointer',
            fontSize: '13px'
          }
        }, '🔓 Logout')
      )
    ),
    // Mobile Overlay
    !showApiKeyPrompt && mobileMenuOpen && React.createElement('div', {
      className: 'sidebar-overlay active',
      onClick: () => setMobileMenuOpen(false)
    }),
    // Main Content
    !showApiKeyPrompt && React.createElement('main', { className: 'main-content' },
      // Top Bar
      React.createElement('div', { className: 'top-bar' },
        React.createElement('div', { className: 'top-bar-title' },
          React.createElement('div', { className: 'breadcrumb' },
            React.createElement('span', { className: 'breadcrumb-item' }, 'Template Janitor'),
            React.createElement('span', { className: 'breadcrumb-separator' }, '›'),
            React.createElement('span', { className: 'breadcrumb-current' }, getPageTitle())
          )
        ),
        React.createElement('div', { className: 'top-bar-actions' },
          activeTab === 'templates' && selectedTemplates.length > 0 && React.createElement(React.Fragment, null,
            React.createElement('span', { className: 'selection-count' }, `${selectedTemplates.length} selected`),
            React.createElement('button', {
              className: 'top-bar-button danger',
              onClick: handleDeleteSelected,
              disabled: loading
            }, 
              React.createElement('i', { className: 'lni lni-trash-can' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 'Delete Selected')
            )
          ),
          activeTab === 'templates' && selectedTemplates.length === 0 && React.createElement('button', {
            className: 'top-bar-button primary',
            onClick: () => handleCleanupTemplates(true),
            disabled: loading
          }, 
            React.createElement('i', { className: 'lni lni-broom' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, 'Cleanup')
          ),
          activeTab === 'templates' && selectedTemplates.length === 0 && templates.some(t => t.duplicate_of) && React.createElement('button', {
            className: 'top-bar-button',
            onClick: handleRemoveDuplicates,
            disabled: loading,
            title: 'Remove templates that duplicate another template for the same app'
          },
            React.createElement('i', { className: 'lni lni-trash-can' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, `Remove duplicates (${templates.filter(t => t.duplicate_of).length})`)
          ),
          activeTab === 'templates' && selectedTemplates.length === 0 && templates.some(t => t.needs_rename && !t.duplicate_of) && React.createElement('button', {
            className: 'top-bar-button',
            onClick: handleFixNames,
            disabled: loading,
            title: 'Rename templates to my-<Name>.xml'
          },
            React.createElement('i', { className: 'lni lni-pencil' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, `Fix names (${templates.filter(t => t.needs_rename && !t.duplicate_of).length})`)
          ),
          activeTab === 'containers' && selectedContainers.length > 0 && React.createElement(React.Fragment, null,
            React.createElement('span', { className: 'selection-count' }, `${selectedContainers.length} selected`),
            React.createElement('button', {
              className: 'top-bar-button danger',
              onClick: () => handleBulkContainerAction('stop'),
              disabled: loading
            }, 
              React.createElement('i', { className: 'lni lni-stop' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 'Stop Selected')
            ),
            React.createElement('button', {
              className: 'top-bar-button secondary',
              onClick: () => handleBulkContainerAction('restart'),
              disabled: loading
            }, 
              React.createElement('i', { className: 'lni lni-reload' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 'Restart Selected')
            ),
            React.createElement('button', {
              className: 'top-bar-button danger',
              onClick: handleDeleteSelectedContainers,
              disabled: loading,
              title: 'Remove the selected containers (images and appdata are kept)'
            },
              React.createElement('i', { className: 'lni lni-trash-can' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 'Delete Selected')
            )
          ),
          activeTab === 'containers' && selectedContainers.length === 0 && React.createElement('button', {
            className: 'top-bar-button primary',
            onClick: fetchContainers,
            disabled: loading
          }, 
            React.createElement('i', { className: 'lni lni-reload' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, 'Refresh')
          ),
          activeTab === 'deleted' && deletedTemplates.length > 0 && React.createElement(React.Fragment, null,
            selectedDeleted.length > 0 && React.createElement('button', {
              className: 'top-bar-button primary',
              onClick: () => restoreDeleted(selectedDeleted),
              disabled: loading
            }, `Restore selected (${selectedDeleted.length})`),
            React.createElement('button', {
              className: 'top-bar-button',
              onClick: () => {
                const ids = newestDeletedIds();
                if (ids.length === 0) { alert('Nothing to restore: every deleted template already exists again.'); return; }
                if (window.confirm(`Restore the newest copy of ${ids.length} deleted template(s) that are missing?`)) restoreDeleted(ids);
              },
              disabled: loading
            }, 'Restore all missing')
          ),
          activeTab === 'backups' && selectedBackups.length > 0 && React.createElement(React.Fragment, null,
            React.createElement('span', { className: 'selection-count' }, `${selectedBackups.length} selected`),
            React.createElement('button', {
              className: 'top-bar-button danger',
              onClick: () => handleBulkBackupAction('delete'),
              disabled: loading
            }, 
              React.createElement('i', { className: 'lni lni-trash-can' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 'Delete Selected')
            )
          ),
          activeTab === 'backups' && selectedBackups.length === 0 && React.createElement('button', {
            className: 'top-bar-button primary',
            onClick: handleCreateBackup,
            disabled: loading
          }, 
            React.createElement('i', { className: 'lni lni-cloud-upload' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, 'Create Backup')
          )
        )
      ),
      // Content Wrapper
      React.createElement('div', { className: 'content-wrapper' },
      activeTab === 'dashboard' && stats ? React.createElement('div', { className: 'dashboard' },
        React.createElement('div', { className: 'stats-grid' },
          React.createElement('div', { 
            className: 'stat-card clickable',
            onClick: () => setActiveTab('templates')
          },
            React.createElement('h3', null, 'Templates'),
            React.createElement('div', { className: 'stat-value' }, stats.total_templates),
            React.createElement('div', { className: 'stat-detail' }, 
              `${stats.matched_templates} matched, ${stats.unmatched_templates} unused`)
          ),
          React.createElement('div', { 
            className: 'stat-card clickable',
            onClick: () => setActiveTab('containers')
          },
            React.createElement('h3', null, 'Containers'),
            React.createElement('div', { className: 'stat-value' }, stats.total_containers),
            React.createElement('div', { className: 'stat-detail' }, 
              `${stats.running_containers} running`)
          ),
          React.createElement('div', { 
            className: 'stat-card clickable',
            onClick: () => setActiveTab('backups')
          },
            React.createElement('h3', null, 'Backups'),
            React.createElement('div', { className: 'stat-value' }, stats.total_backups)
          )
        ),
        // Pie Chart
        stats.total_templates > 0 && React.createElement('div', { className: 'chart-section' },
          React.createElement('h3', null, 'Template Status Overview'),
          React.createElement(PieChart, {
            matched: stats.matched_templates,
            unmatched: stats.unmatched_templates
          })
        ),
        stats.unmatched_templates > 0 && React.createElement('div', { className: 'alert alert-warning' },
          React.createElement('strong', null, `⚠️ ${stats.unmatched_templates} unused templates detected`)
        ),
        React.createElement('div', { className: 'quick-actions' },
          React.createElement('h3', null, 'Quick Actions'),
          React.createElement('button', { onClick: () => handleCreateBackup(), disabled: loading }, 
            React.createElement('i', { className: 'lni lni-cloud-upload' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, 'Create Backup')
          ),
          React.createElement('button', { onClick: () => fetchStats() }, 
            React.createElement('i', { className: 'lni lni-reload' }),
            React.createElement('span', { style: { marginLeft: '4px' } }, 'Refresh Stats')
          ),
            ),
        // Migration Guide Section
        React.createElement('div', { className: 'migration-guide-section' },
          React.createElement('h3', null, 
            React.createElement('i', { className: 'lni lni-book', style: { marginRight: '8px' } }),
            'Docker Migration Guides'
          ),
          React.createElement('div', { className: 'migration-cards' },
            // vDisk to Folder Guide
            React.createElement('div', { className: 'migration-card' },
              React.createElement('h4', null, '🔄 vDisk → Folder Migration'),
              React.createElement('p', { className: 'migration-desc' }, 'Convert your Docker containers from vdisk.img to folder-based storage'),
              React.createElement('div', { className: 'pros-cons' },
                React.createElement('div', { className: 'pros' },
                  React.createElement('strong', null, '✅ Pros:'),
                  React.createElement('ul', null,
                    React.createElement('li', null, 'Better performance'),
                    React.createElement('li', null, 'Easier backups'),
                    React.createElement('li', null, 'No size limits'),
                    React.createElement('li', null, 'Direct file access')
                  )
                ),
                React.createElement('div', { className: 'cons' },
                  React.createElement('strong', null, '⚠️ Cons:'),
                  React.createElement('ul', null,
                    React.createElement('li', null, 'Requires migration time'),
                    React.createElement('li', null, 'Need free space'),
                    React.createElement('li', null, 'Risk if not backed up')
                  )
                )
              ),
              React.createElement('button', {
                className: 'migration-button',
                onClick: () => window.open('/static/vdisk-to-folder.html', '_blank')
              }, '📖 View Guide')
            ),
            // Folder to vDisk Guide
            React.createElement('div', { className: 'migration-card' },
              React.createElement('h4', null, '🔄 Folder → vDisk Migration'),
              React.createElement('p', { className: 'migration-desc' }, 'Convert your Docker containers from folder-based to vdisk.img storage'),
              React.createElement('div', { className: 'pros-cons' },
                React.createElement('div', { className: 'pros' },
                  React.createElement('strong', null, '✅ Pros:'),
                  React.createElement('ul', null,
                    React.createElement('li', null, 'Single file simplicity'),
                    React.createElement('li', null, 'Easier to move'),
                    React.createElement('li', null, 'Contained environment')
                  )
                ),
                React.createElement('div', { className: 'cons' },
                  React.createElement('strong', null, '⚠️ Cons:'),
                  React.createElement('ul', null,
                    React.createElement('li', null, 'Size limitations'),
                    React.createElement('li', null, 'Slower performance'),
                    React.createElement('li', null, 'Harder to backup'),
                    React.createElement('li', null, 'No direct file access')
                  )
                )
              ),
              React.createElement('button', {
                className: 'migration-button',
                onClick: () => window.open('/static/folder-to-vdisk.html', '_blank')
              }, '📖 View Guide')
            )
          ),
          React.createElement('div', { className: 'migration-note' },
            React.createElement('strong', null, '💡 Tip: '),
            React.createElement('span', null, 'Always create a backup before migrating! Use the backup feature above.')
          )
        )
      ) : null,
      activeTab === 'templates' ? React.createElement('div', { className: 'templates' },
        // No section header - actions moved to top bar
        // Search and Filter Bar
        React.createElement('div', { className: 'filter-bar' },
          React.createElement('div', { className: 'search-box' },
            React.createElement('input', {
              type: 'text',
              placeholder: '🔍 Search templates...',
              value: searchTerm,
              onChange: (e) => setSearchTerm(e.target.value),
              className: 'search-input'
            }),
            searchTerm && React.createElement('button', {
              onClick: () => setSearchTerm(''),
              className: 'clear-search',
              title: 'Clear search'
            }, '✕')
          ),
          React.createElement('div', { className: 'filter-controls' },
            React.createElement('select', {
              value: filterStatus,
              onChange: (e) => setFilterStatus(e.target.value),
              className: 'filter-select'
            },
              React.createElement('option', { value: 'all' }, 'All Templates'),
              React.createElement('option', { value: 'matched' }, '✓ Matched Only'),
              React.createElement('option', { value: 'unmatched' }, '✗ Unused Only'),
              React.createElement('option', { value: 'rename' }, '✎ Needs Rename'),
              React.createElement('option', { value: 'duplicate' }, '⧉ Duplicates')
            ),
            React.createElement('select', {
              value: sortBy,
              onChange: (e) => setSortBy(e.target.value),
              className: 'filter-select'
            },
              React.createElement('option', { value: 'name' }, 'Sort: Name'),
              React.createElement('option', { value: 'size' }, 'Sort: Size'),
              React.createElement('option', { value: 'date' }, 'Sort: Date')
            )
          )
        ),
        loading ? React.createElement('div', { className: 'loading' }, 'Loading...') : 
        React.createElement('div', { className: 'table-container' },
          React.createElement('table', null,
            React.createElement('thead', null,
              React.createElement('tr', null,
                React.createElement('th', null, 
                  React.createElement('input', { 
                    type: 'checkbox',
                    onChange: (e) => {
                      // Only the rows currently shown (respects the search and Matched/Unused filters)
                      const visible = getFilteredAndSortedTemplates().map(t => t.filename);
                      if (e.target.checked) {
                        setSelectedTemplates(prev => Array.from(new Set([...prev, ...visible])));
                      } else {
                        setSelectedTemplates(prev => prev.filter(f => !visible.includes(f)));
                      }
                    },
                    checked: (() => {
                      const visible = getFilteredAndSortedTemplates();
                      return visible.length > 0 && visible.every(t => selectedTemplates.includes(t.filename));
                    })()
                  })
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleTemplateSort('status'),
                  style: { cursor: 'pointer' }
                }, 
                  'Status ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(templateSortBy, 'status', templateSortOrder)
                  )
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleTemplateSort('name'),
                  style: { cursor: 'pointer' }
                }, 
                  'Template ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(templateSortBy, 'name', templateSortOrder)
                  )
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleTemplateSort('container'),
                  style: { cursor: 'pointer' }
                }, 
                  'Container ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(templateSortBy, 'container', templateSortOrder)
                  )
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleTemplateSort('size'),
                  style: { cursor: 'pointer' }
                }, 
                  'Size ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(templateSortBy, 'size', templateSortOrder)
                  )
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleTemplateSort('date'),
                  style: { cursor: 'pointer' }
                }, 
                  'Modified ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(templateSortBy, 'date', templateSortOrder)
                  )
                )
              )
            ),
            React.createElement('tbody', null,
              getFilteredAndSortedTemplates().map(template => React.createElement(React.Fragment, { key: template.filename },
                // Main template row
                React.createElement('tr', { 
                className: `${template.matched ? '' : 'unused'} ${selectedRow === template.filename ? 'selected-row' : ''}`,
                onClick: () => setSelectedRow(selectedRow === template.filename ? null : template.filename),
                style: { cursor: 'pointer' }
              },
                React.createElement('td', { className: 'checkbox-cell' },
                  React.createElement('input', {
                    type: 'checkbox',
                    checked: selectedTemplates.includes(template.filename),
                    onChange: (e) => { e.stopPropagation(); toggleTemplateSelection(template.filename); }
                  })
                ),
                React.createElement('td', null,
                  template.matched ? 
                    React.createElement('span', { className: 'status-badge status-matched' }, '✓ Matched') :
                    React.createElement('span', { className: 'status-badge status-unused' }, '✗ Unused')
                ),
                React.createElement('td', null,
                  React.createElement('strong', null, template.filename),
                  template.duplicate_of ? React.createElement('div', { style: { fontSize: '12px', color: 'var(--unraid-text-secondary)' } },
                    `Duplicate of ${template.duplicate_of}`) :
                  template.needs_rename && React.createElement('div', { style: { fontSize: '12px', color: 'var(--unraid-text-secondary)' } },
                    `Should be ${template.proper_filename}`)),
                React.createElement('td', null,
                  template.container ? 
                    React.createElement('span', { className: 'container-name' }, template.container.name) :
                    React.createElement('span', { className: 'text-muted' }, '-')
                ),
                React.createElement('td', null, formatBytes(template.size)),
                React.createElement('td', null, formatDate(template.modified))
                ),
                // Actions row (only when selected)
                selectedRow === template.filename && React.createElement('tr', { className: 'actions-row' },
                  React.createElement('td', { className: 'checkbox-cell' }, ''), // Empty checkbox cell
                  React.createElement('td', { className: 'actions-cell' },
                React.createElement('div', { className: 'template-actions' },
                    React.createElement('button', { 
                        className: 'btn btn-primary',
                        onClick: (e) => { e.stopPropagation(); handleViewTemplate(template.filename); },
                      title: 'View/Edit template'
                    }, 
                        React.createElement('i', { className: 'lni lni-eye' }),
                        React.createElement('span', { style: { marginLeft: '4px' } }, 'View')
                    ),
                    React.createElement('button', {
                        className: 'btn btn-secondary',
                        onClick: (e) => { e.stopPropagation(); handleRenameTemplate(template.filename); },
                      title: 'Rename template'
                    }, 
                        React.createElement('i', { className: 'lni lni-pencil' }),
                      React.createElement('span', { style: { marginLeft: '4px' } }, 'Rename')
                    ),
                    React.createElement('button', {
                        className: 'btn btn-secondary',
                        onClick: (e) => { e.stopPropagation(); handleCloneTemplate(template.filename); },
                      title: 'Clone template'
                    }, 
                        React.createElement('i', { className: 'lni lni-files' }),
                      React.createElement('span', { style: { marginLeft: '4px' } }, 'Clone')
                    ),
                    React.createElement('button', {
                        className: 'btn btn-danger',
                        onClick: (e) => { e.stopPropagation(); handleDeleteTemplate(template.filename); },
                      title: 'Delete template'
                    }, 
                        React.createElement('i', { className: 'lni lni-trash-can' }),
                      React.createElement('span', { style: { marginLeft: '4px' } }, 'Delete')
                    )
                  )
                  ),
                  React.createElement('td', null, ''), // Empty container cell
                  React.createElement('td', null, ''), // Empty size cell
                  React.createElement('td', null, '')  // Empty modified cell
                )
              ))
            )
          )
        )
      ) : null,
      activeTab === 'containers' ? React.createElement('div', { className: 'containers' },
        // No section header - actions moved to top bar
        // Search and Filter Bar
        React.createElement('div', { className: 'filter-bar' },
          React.createElement('div', { className: 'search-box' },
            React.createElement('input', {
              type: 'text',
              placeholder: '🔍 Search containers...',
              value: searchTerm,
              onChange: (e) => setSearchTerm(e.target.value),
              className: 'search-input'
            }),
            searchTerm && React.createElement('button', {
              onClick: () => setSearchTerm(''),
              className: 'clear-search',
              title: 'Clear search'
            }, '✕')
          ),
          React.createElement('div', { className: 'filter-controls' },
            React.createElement('select', {
              value: containerFilter,
              onChange: (e) => setContainerFilter(e.target.value),
              className: 'filter-select'
            },
              React.createElement('option', { value: 'all' }, 'All Containers'),
              React.createElement('option', { value: 'running' }, '🟢 Running Only'),
              React.createElement('option', { value: 'stopped' }, '🔴 Stopped Only')
            ),
            React.createElement('select', {
              value: containerSortBy,
              onChange: (e) => setContainerSortBy(e.target.value),
              className: 'filter-select'
            },
              React.createElement('option', { value: 'name' }, 'Sort: Name'),
              React.createElement('option', { value: 'image' }, 'Sort: Image'),
              React.createElement('option', { value: 'state' }, 'Sort: State')
            )
          )
        ),
        loading ? React.createElement('div', { className: 'loading' }, 'Loading...') : 
        React.createElement('div', { className: 'table-container' },
          React.createElement('table', null,
            React.createElement('thead', null,
              React.createElement('tr', null,
                React.createElement('th', null, 
                  React.createElement('input', { 
                    type: 'checkbox',
                    onChange: (e) => {
                      // Only the rows currently shown (respects the search and Running/Stopped filters)
                      const visible = getFilteredAndSortedContainers().map(c => c.id);
                      if (e.target.checked) {
                        setSelectedContainers(prev => Array.from(new Set([...prev, ...visible])));
                      } else {
                        setSelectedContainers(prev => prev.filter(id => !visible.includes(id)));
                      }
                    },
                    checked: (() => {
                      const visible = getFilteredAndSortedContainers();
                      return visible.length > 0 && visible.every(c => selectedContainers.includes(c.id));
                    })()
                  })
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleContainerSort('name'),
                  style: { cursor: 'pointer' }
                }, 
                  'Name ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(containerSortBy, 'name', containerSortOrder)
                  )
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleContainerSort('image'),
                  style: { cursor: 'pointer' }
                }, 
                  'Image ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(containerSortBy, 'image', containerSortOrder)
                  )
                ),
                React.createElement('th', { 
                  className: 'sortable',
                  onClick: () => handleContainerSort('state'),
                  style: { cursor: 'pointer' }
                }, 
                  'State ',
                  React.createElement('span', { className: 'sort-icon' }, 
                    getSortIcon(containerSortBy, 'state', containerSortOrder)
                  )
                ),
                React.createElement('th', null, 'Template')
              )
            ),
            React.createElement('tbody', null,
              getFilteredAndSortedContainers().map(container => React.createElement(React.Fragment, { key: container.id },
                // Main container row
                React.createElement('tr', { 
                  className: `${selectedContainerRow === container.id ? 'selected-row' : ''}`,
                  onClick: () => setSelectedContainerRow(selectedContainerRow === container.id ? null : container.id),
                  style: { cursor: 'pointer' }
              },
                React.createElement('td', { className: 'checkbox-cell' },
                  React.createElement('input', {
                    type: 'checkbox',
                      checked: selectedContainers.includes(container.id),
                      onChange: (e) => { e.stopPropagation(); toggleContainerSelection(container.id); }
                    })
                  ),
                React.createElement('td', null,
                  React.createElement('strong', null, container.name),
                  React.createElement('div', { className: 'text-small text-muted' }, container.id)
                ),
                React.createElement('td', { className: 'text-small' }, container.image),
                React.createElement('td', null,
                  React.createElement('span', { className: `badge badge-${container.state}` }, container.status)
                ),
                React.createElement('td', null,
                  container.has_template ? 
                    React.createElement('span', { className: 'status-badge status-matched' }, 
                      `✓ ${container.template.filename}`) :
                    React.createElement('span', { className: 'status-badge status-warning' }, 
                      '⚠️ No template')
                )
                ),
                // Actions row (only when selected)
                selectedContainerRow === container.id && React.createElement('tr', { className: 'actions-row' },
                  React.createElement('td', { colSpan: 1, className: 'actions-cell' }, ''), // Empty checkbox cell
                  React.createElement('td', null, ''), // Empty name cell
                  React.createElement('td', null, ''), // Empty image cell
                  React.createElement('td', { className: 'actions-cell' },
                React.createElement('div', { className: 'container-actions' },
                      container.state === 'running' ? React.createElement(React.Fragment, null,
                    React.createElement('button', { 
                          className: 'btn btn-primary',
                          onClick: (e) => { e.stopPropagation(); handleContainerAction(container.name, 'stop'); },
                          disabled: loading,
                          title: 'Stop container'
                        }, 
                          React.createElement('i', { className: 'lni lni-stop' }),
                          React.createElement('span', { style: { marginLeft: '4px' } }, 'Stop')
                        ),
                        React.createElement('button', {
                          className: 'btn btn-secondary',
                          onClick: (e) => { e.stopPropagation(); handleContainerAction(container.name, 'restart'); },
                          disabled: loading,
                          title: 'Restart container'
                        }, 
                          React.createElement('i', { className: 'lni lni-reload' }),
                          React.createElement('span', { style: { marginLeft: '4px' } }, 'Restart')
                        )
                      ) : React.createElement('button', {
                        className: 'btn btn-success',
                        onClick: (e) => { e.stopPropagation(); handleContainerAction(container.name, 'start'); },
                        disabled: loading,
                        title: 'Start container'
                      }, 
                        React.createElement('i', { className: 'lni lni-play' }),
                        React.createElement('span', { style: { marginLeft: '4px' } }, 'Start')
                      )
                  )
                  ),
                  React.createElement('td', null, '')  // Empty template cell
                )
              ))
              )
            )
          )
      ) : null,
      activeTab === 'deleted' ? React.createElement('div', { className: 'templates' },
        React.createElement('div', { className: 'filter-bar' },
          React.createElement('div', { className: 'search-box' },
            React.createElement('input', {
              type: 'text',
              placeholder: '🔍 Search deleted templates...',
              value: searchTerm,
              onChange: (e) => setSearchTerm(e.target.value),
              className: 'search-input'
            })
          )
        ),
        React.createElement('p', { style: { color: 'var(--unraid-text-secondary)', margin: '8px 0 12px' } },
          'Every template you delete is kept here. Restore puts it back in your templates folder under its original name.'),
        (() => {
          const rows = deletedTemplates.filter(d => !searchTerm || d.filename.toLowerCase().includes(searchTerm.toLowerCase()));
          if (rows.length === 0) {
            return React.createElement('div', { className: 'empty-state' }, deletedTemplates.length === 0 ? 'No deleted templates.' : 'No matches.');
          }
          return React.createElement('div', { className: 'table-container' },
            React.createElement('table', null,
              React.createElement('thead', null,
                React.createElement('tr', null,
                  React.createElement('th', null,
                    React.createElement('input', {
                      type: 'checkbox',
                      onChange: (e) => {
                        const visible = rows.map(r => r.id);
                        setSelectedDeleted(prev => e.target.checked
                          ? Array.from(new Set([...prev, ...visible]))
                          : prev.filter(i => !visible.includes(i)));
                      },
                      checked: rows.length > 0 && rows.every(r => selectedDeleted.includes(r.id))
                    })
                  ),
                  React.createElement('th', null, 'Template'),
                  React.createElement('th', null, 'Deleted'),
                  React.createElement('th', null, 'Size'),
                  React.createElement('th', null, 'Status'),
                  React.createElement('th', null, '')
                )
              ),
              React.createElement('tbody', null,
                rows.map(d => React.createElement('tr', { key: d.id },
                  React.createElement('td', null,
                    React.createElement('input', {
                      type: 'checkbox',
                      checked: selectedDeleted.includes(d.id),
                      onChange: () => setSelectedDeleted(prev => prev.includes(d.id) ? prev.filter(i => i !== d.id) : [...prev, d.id])
                    })
                  ),
                  React.createElement('td', null, d.filename),
                  React.createElement('td', null, new Date(d.deleted_at).toLocaleString()),
                  React.createElement('td', null, `${(d.size / 1024).toFixed(1)} KB`),
                  React.createElement('td', null,
                    d.exists
                      ? React.createElement('span', { className: 'status-badge status-unused' }, 'Name in use')
                      : React.createElement('span', { className: 'status-badge status-matched' }, 'Can restore')),
                  React.createElement('td', null,
                    React.createElement('button', {
                      className: 'btn btn-primary btn-small',
                      onClick: () => restoreDeleted([d.id]),
                      disabled: loading
                    }, 'Restore'))
                ))
              )
            )
          );
        })()
      ) : null,
      activeTab === 'plugins' ? React.createElement('div', { className: 'templates' },
        React.createElement('div', { style: { border: '1px solid var(--unraid-warning)', background: 'var(--unraid-bg-secondary)', color: 'var(--unraid-text-primary)', borderLeft: '4px solid var(--unraid-warning)', borderRadius: '8px', padding: '12px 14px', margin: '8px 0 14px' } },
          React.createElement('strong', null, 'Be careful - deleting the wrong thing can break a plugin or lose data.'),
          React.createElement('div', { style: { marginTop: '6px' } },
            'Only remove something when you are sure it is not used. Plugin settings, backup repositories, encryption keys and passwords can live in these folders and are not recoverable if they are lost without a copy. ' +
            'Everything removed here is moved to your backups folder (deleted-plugins) and can be restored below, but keep your own backup of the flash drive too.')),
        !plugins.available ? React.createElement('div', { className: 'empty-state' },
          'The flash drive is not mounted. Add a path mapping from /boot/config on the server to /flash in this container (the template has it as "Flash Config").') :
        React.createElement(React.Fragment, null,
          React.createElement('div', { className: 'filter-bar' },
            React.createElement('div', { className: 'search-box' },
              React.createElement('input', {
                type: 'text',
                placeholder: '🔍 Search plugins...',
                value: searchTerm,
                onChange: (e) => setSearchTerm(e.target.value),
                className: 'search-input'
              })
            ),
            React.createElement('div', { className: 'filter-controls' },
              React.createElement('button', {
                className: 'btn btn-danger',
                onClick: handleDeletePlugins,
                disabled: loading || selectedPlugins.length === 0
              }, `Remove selected (${selectedPlugins.length})`)
            )
          ),
          [
            { tier: 'safe', title: 'Left behind by plugins you uninstalled',
              text: 'Old install files and folders that carry a removed plugin\'s own name. Usually safe, but check "old copy" rows: they are the last version you had if you want to roll back.' },
            { tier: 'review', title: 'Check before deleting',
              text: 'Not confirmed to be unused. Look at "Last changed": a folder changed recently is probably in use. Nothing here is selected for you.' }
          ].map(section => {
            const rows = getPluginRows(section.tier);
            return React.createElement('div', { key: section.tier, style: { marginTop: '18px' } },
              React.createElement('h3', { style: { margin: '0 0 4px' } }, `${section.title} (${rows.length})`),
              React.createElement('p', { style: { color: 'var(--unraid-text-secondary)', margin: '0 0 8px' } }, section.text),
              rows.length === 0 ? React.createElement('div', { className: 'empty-state' }, 'Nothing here.') :
              React.createElement('div', { className: 'table-container' },
                React.createElement('table', null,
                  React.createElement('thead', null,
                    React.createElement('tr', null,
                      React.createElement('th', null,
                        React.createElement('input', {
                          type: 'checkbox',
                          onChange: (e) => {
                            const visible = rows.map(r => r.key);
                            setSelectedPlugins(prev => e.target.checked
                              ? Array.from(new Set([...prev, ...visible]))
                              : prev.filter(k => !visible.includes(k)));
                          },
                          checked: rows.every(r => selectedPlugins.includes(r.key))
                        })
                      ),
                      React.createElement('th', null, 'Name'),
                      React.createElement('th', null, 'Last changed'),
                      React.createElement('th', null, 'Size'),
                      React.createElement('th', null, 'Why it is listed')
                    )
                  ),
                  React.createElement('tbody', null,
                    rows.map(r => React.createElement('tr', { key: r.key },
                      React.createElement('td', null,
                        React.createElement('input', {
                          type: 'checkbox',
                          checked: selectedPlugins.includes(r.key),
                          onChange: () => setSelectedPlugins(prev => prev.includes(r.key) ? prev.filter(k => k !== r.key) : [...prev, r.key])
                        })
                      ),
                      React.createElement('td', null, r.isFolder ? `${r.name}/` : r.name, r.version ? ` (${r.version})` : ''),
                      React.createElement('td', null, r.modified ? new Date(r.modified).toLocaleDateString() : '-'),
                      React.createElement('td', null, formatSize(r.size) + (r.files !== undefined ? `, ${r.files} file${r.files === 1 ? '' : 's'}` : '')),
                      React.createElement('td', null, r.note)
                    ))
                  )
                )
              )
            );
          }),
          React.createElement('h3', { style: { margin: '24px 0 8px' } }, `Installed plugins (${plugins.installed.length}) - not touched`),
          React.createElement('div', { style: { color: 'var(--unraid-text-secondary)' } },
            plugins.installed.length ? plugins.installed.map(p => p.name + (p.version ? ` ${p.version}` : '')).join(', ') : 'None found'),
          deletedPlugins.length > 0 && React.createElement(React.Fragment, null,
            React.createElement('h3', { style: { margin: '24px 0 8px' } }, `Deleted from this tab (${deletedPlugins.length})`),
            React.createElement('div', { className: 'table-container' },
              React.createElement('table', null,
                React.createElement('tbody', null,
                  deletedPlugins.map(d => React.createElement('tr', { key: d.id },
                    React.createElement('td', null, (d.kind === 'removed' || d.kind === 'error') ? d.name : `${d.name}/`),
                    React.createElement('td', null, new Date(d.deleted_at).toLocaleString()),
                    React.createElement('td', null, formatSize(d.size)),
                    React.createElement('td', null,
                      d.exists
                        ? React.createElement('span', { className: 'status-badge status-unused' }, 'Name in use')
                        : React.createElement('span', { className: 'status-badge status-matched' }, 'Can restore')),
                    React.createElement('td', null,
                      React.createElement('button', {
                        className: 'btn btn-primary btn-small',
                        onClick: () => handleRestorePlugins([d.id]),
                        disabled: loading || d.exists
                      }, 'Restore'))
                  ))
                )
              )
            )
          )
        )
      ) : null,
      activeTab === 'backups' ? React.createElement('div', { className: 'backups' },
        // No section header - actions moved to top bar
        // Search and Filter Bar
        React.createElement('div', { className: 'filter-bar' },
          React.createElement('div', { className: 'search-box' },
            React.createElement('input', {
              type: 'text',
              placeholder: '🔍 Search backups...',
              value: searchTerm,
              onChange: (e) => setSearchTerm(e.target.value),
              className: 'search-input'
            }),
            searchTerm && React.createElement('button', {
              onClick: () => setSearchTerm(''),
              className: 'clear-search',
              title: 'Clear search'
            }, '✕')
          ),
          React.createElement('div', { className: 'filter-controls' },
            React.createElement('select', {
              value: filterStatus,
              onChange: (e) => setFilterStatus(e.target.value),
              className: 'filter-select'
            },
              React.createElement('option', { value: 'all' }, 'All Backups'),
              React.createElement('option', { value: 'recent' }, '📅 Recent Only'),
              React.createElement('option', { value: 'large' }, '📦 Large Only')
            ),
            React.createElement('select', {
              value: backupSortBy,
              onChange: (e) => setBackupSortBy(e.target.value),
              className: 'filter-select'
            },
              React.createElement('option', { value: 'name' }, 'Sort: Name'),
              React.createElement('option', { value: 'date' }, 'Sort: Date'),
              React.createElement('option', { value: 'size' }, 'Sort: Size')
            )
          )
        ),
        loading ? React.createElement('div', { className: 'loading' }, 'Loading...') : 
        backups.length === 0 ? 
          React.createElement('div', { className: 'empty-state' },
            React.createElement('p', null, 'No backups yet. Create your first backup to get started.'),
            React.createElement('button', { 
              className: 'btn btn-primary',
              onClick: handleCreateBackup, 
              disabled: loading 
            }, 
              React.createElement('i', { className: 'lni lni-cloud-upload' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 'Create Backup')
            )
          ) :
          React.createElement('div', { className: 'table-container' },
            React.createElement('table', null,
              React.createElement('thead', null,
                React.createElement('tr', null,
                  React.createElement('th', { style: { width: '40px' } }, 
                    React.createElement('input', {
                      type: 'checkbox',
                      checked: selectedBackups.length === getFilteredAndSortedBackups().length && getFilteredAndSortedBackups().length > 0,
                      onChange: (e) => {
                        if (e.target.checked) {
                          setSelectedBackups(getFilteredAndSortedBackups().map(b => b.name));
                        } else {
                          setSelectedBackups([]);
                        }
                      }
                    })
                  ),
                  React.createElement('th', { 
                    className: 'sortable',
                    onClick: () => handleBackupSort('name'),
                    style: { cursor: 'pointer' }
                  }, 
                    'Backup Name ',
                    React.createElement('span', { className: 'sort-icon' }, 
                      getSortIcon(backupSortBy, 'name', backupSortOrder)
                    )
                  ),
                  React.createElement('th', { 
                    className: 'sortable',
                    onClick: () => handleBackupSort('date'),
                    style: { cursor: 'pointer' }
                  }, 
                    'Created ',
                    React.createElement('span', { className: 'sort-icon' }, 
                      getSortIcon(backupSortBy, 'date', backupSortOrder)
                    )
                  ),
                  React.createElement('th', { 
                    className: 'sortable',
                    onClick: () => handleBackupSort('size'),
                    style: { cursor: 'pointer' }
                  }, 
                    'Size ',
                    React.createElement('span', { className: 'sort-icon' }, 
                      getSortIcon(backupSortBy, 'size', backupSortOrder)
                    )
                  ),
                  React.createElement('th', { 
                    className: 'sortable',
                    onClick: () => handleBackupSort('containers'),
                    style: { cursor: 'pointer' }
                  }, 
                    'Containers ',
                    React.createElement('span', { className: 'sort-icon' }, 
                      getSortIcon(backupSortBy, 'containers', backupSortOrder)
                    )
                  ),
                  React.createElement('th', { 
                    className: 'sortable',
                    onClick: () => handleBackupSort('templates'),
                    style: { cursor: 'pointer' }
                  }, 
                    'Templates ',
                    React.createElement('span', { className: 'sort-icon' }, 
                      getSortIcon(backupSortBy, 'templates', backupSortOrder)
                    )
                  )
                )
              ),
              React.createElement('tbody', null,
                getFilteredAndSortedBackups().map(backup => React.createElement(React.Fragment, { key: backup.name },
                  React.createElement('tr', { 
                    onClick: () => setSelectedBackupRow(selectedBackupRow === backup.name ? null : backup.name),
                    style: { cursor: 'pointer' }
                  },
                    React.createElement('td', { onClick: (e) => e.stopPropagation() },
                      React.createElement('input', {
                        type: 'checkbox',
                        checked: selectedBackups.includes(backup.name),
                        onChange: () => toggleBackupSelection(backup.name)
                      })
                    ),
                    React.createElement('td', null,
                      React.createElement('strong', null, backup.name)
                    ),
                    React.createElement('td', null, formatDate(backup.created)),
                    React.createElement('td', null, formatBytes(backup.size)),
                    React.createElement('td', null, backup.container_count || 0),
                    React.createElement('td', null, backup.template_count || 0)
                  ),
                  selectedBackupRow === backup.name && React.createElement('tr', { className: 'actions-row' },
                    React.createElement('td', { colSpan: 6, className: 'actions-cell' },
              React.createElement('div', { className: 'backup-actions' },
                React.createElement('button', { 
                          className: 'btn btn-primary',
                  onClick: () => handleRestoreBackup(backup.name),
                          disabled: loading,
                          title: 'Restore backup'
                }, 
                  React.createElement('i', { className: 'lni lni-reload' }),
                  React.createElement('span', { style: { marginLeft: '4px' } }, 'Restore')
                ),
                React.createElement('button', { 
                          className: 'btn btn-danger',
                  onClick: () => handleDeleteBackup(backup.name),
                          disabled: loading,
                          title: 'Delete backup'
                }, 
                  React.createElement('i', { className: 'lni lni-trash-can' }),
                  React.createElement('span', { style: { marginLeft: '4px' } }, 'Delete')
                        )
                      )
                )
              )
            ))
          )
        )
      )) : null,
      // Footer
      !showApiKeyPrompt && React.createElement('footer', { className: 'app-footer' },
        React.createElement('div', { className: 'footer-content' },
          React.createElement('div', { className: 'footer-left' },
            React.createElement('span', { className: 'footer-text' }, 
              'Template Janitor v', version?.version || 'Loading...'
            )
          ),
          React.createElement('div', { className: 'footer-center' },
            updateInfo?.update_available && React.createElement('div', { className: 'update-notification' },
              React.createElement('i', { className: 'lni lni-arrow-up' }),
              React.createElement('span', null, 'Update available: v', updateInfo.latest_version),
              React.createElement('button', {
                className: 'btn btn-sm btn-primary',
                onClick: () => window.open(updateInfo.release_url, '_blank', 'noopener')
              }, 'View release')
            ),
            updateInfo && !updateInfo.update_available && React.createElement('div', {
              className: `update-notification ${updateInfo.error ? 'warn' : 'ok'}`
            },
              React.createElement('span', null, updateInfo.error || updateInfo.message || `You're up to date (v${updateInfo.current_version})`)
            )
          ),
          React.createElement('div', { className: 'footer-right' },
            React.createElement('button', {
              className: 'btn btn-sm btn-secondary',
              onClick: checkForUpdates,
              disabled: checkingUpdates,
              title: 'Check for updates'
            },
              checkingUpdates ? 
                React.createElement('i', { className: 'lni lni-spinner-arrow' }) :
                React.createElement('i', { className: 'lni lni-reload' }),
              React.createElement('span', { style: { marginLeft: '4px' } }, 
                checkingUpdates ? 'Checking...' : 'Check Updates'
              )
            )
          )
        )
      ),
      // Mobile Menu Button
      !showApiKeyPrompt && React.createElement('button', {
        className: 'mobile-menu-button',
        onClick: () => setMobileMenuOpen(!mobileMenuOpen)
      }, mobileMenuOpen ? '✕' : '☰')
  )));
}

// Export for global access
window.App = App;