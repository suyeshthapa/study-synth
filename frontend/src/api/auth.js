import apiClient from './apiClient';

const authService = {
  signup: async (userData) => {
    const response = await apiClient.post('/api/auth/register/', userData);
    return response.data;
  },
};

export default authService;
