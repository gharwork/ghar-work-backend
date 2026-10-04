
from rest_framework import status
from rest_framework.response import Response


class ApiResponse:
    @staticmethod
    def success(message=None,data=None,status_code=status.HTTP_200_OK):
        response_data = {
            "success": True,
            "message": message,
            "data": data,
        }
        return Response(response_data, status=status_code)
    
    @staticmethod
    def error(message="Error", status_code=status.HTTP_400_BAD_REQUEST, data=None):
        response_data = {
            "success": False,
            "message": message,
            "data": data,
        }
        return Response(response_data, status=status_code)